"""Generate deterministic CI fixtures (images, EXIF, GPX, video, VOC, D2 masks, dummy ONNX).

All generated fixtures under `tests/fixtures/` are deterministic (seed=0) and kept <= 5 MB total.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2
import numpy as np
import onnx
import piexif
from onnx import TensorProto, helper, numpy_helper
from PIL import Image

logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
DEMO_DIR = REPO_ROOT / "data" / "demo"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _make_asphalt_base(rng: np.random.Generator, width: int = 640, height: int = 384) -> np.ndarray:
    """Create textured synthetic asphalt image (BGR uint8) with high Laplacian variance."""
    base = np.full((height, width, 3), 115, dtype=np.float32)
    # Tiled fine grain keeps JPEG/MP4 compact while preserving high Laplacian sharpness
    tile = rng.normal(0.0, 14.0, size=(64, 64, 1)).astype(np.float32)
    noise = np.tile(tile, (height // 64 + 1, width // 64 + 1, 1))[:height, :width, :]
    img = np.clip(base + noise, 25, 230).astype(np.uint8)
    # Add sharp lane markings and road texture grid lines on bottom half
    cv2.line(
        img,
        (int(width * 0.12), height - 1),
        (int(width * 0.35), int(height * 0.45)),
        (210, 210, 210),
        3,
    )
    cv2.line(
        img,
        (int(width * 0.88), height - 1),
        (int(width * 0.65), int(height * 0.45)),
        (210, 210, 210),
        3,
    )
    # Dashed center stripe for additional sharp edges
    for y in range(int(height * 0.48), height - 10, 36):
        cv2.line(img, (width // 2, y), (width // 2, min(y + 18, height - 1)), (200, 200, 190), 2)
    # Horizon band on top third
    img[: int(height * 0.35), :] = np.clip(
        img[: int(height * 0.35), :].astype(np.int16) + 30, 0, 225
    ).astype(np.uint8)
    return img


def _draw_pothole(img: np.ndarray, cx: int, cy: int, rx: int, ry: int) -> np.ndarray:
    out = img.copy()
    cv2.ellipse(out, (cx, cy), (rx, ry), 0, 0, 360, (35, 35, 38), -1)
    cv2.ellipse(out, (cx, cy), (rx, ry), 0, 0, 360, (18, 18, 20), 2)
    return out


def _draw_crack(img: np.ndarray, pts: list[tuple[int, int]]) -> np.ndarray:
    out = img.copy()
    arr = np.array(pts, dtype=np.int32).reshape((-1, 1, 2))
    cv2.polylines(out, [arr], isClosed=False, color=(25, 25, 25), thickness=2)
    return out


def _deg_to_dms_rational(
    deg_float: float,
) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    deg_abs = abs(deg_float)
    d = int(deg_abs)
    m_float = (deg_abs - d) * 60.0
    m = int(m_float)
    s = round((m_float - m) * 60.0 * 10000)
    return ((d, 1), (m, 1), (s, 10000))


def _save_jpeg(
    bgr: np.ndarray,
    path: Path,
    *,
    quality: int = 75,
    gps: tuple[float, float, float] | None = None,
    captured_at: datetime | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    if gps is not None:
        lat, lon, heading = gps
        lat_ref = b"N" if lat >= 0 else b"S"
        lon_ref = b"E" if lon >= 0 else b"W"
        exif_dict: dict[str, dict[int, object]] = {
            "0th": {},
            "Exif": {},
            "GPS": {
                piexif.GPSIFD.GPSLatitudeRef: lat_ref,
                piexif.GPSIFD.GPSLatitude: _deg_to_dms_rational(lat),
                piexif.GPSIFD.GPSLongitudeRef: lon_ref,
                piexif.GPSIFD.GPSLongitude: _deg_to_dms_rational(lon),
                piexif.GPSIFD.GPSImgDirectionRef: b"T",
                piexif.GPSIFD.GPSImgDirection: (round(heading * 100), 100),
            },
            "1st": {},
        }
        if captured_at is not None:
            dt_str = captured_at.strftime("%Y:%m:%d %H:%M:%S").encode("ascii")
            exif_dict["Exif"][piexif.ExifIFD.DateTimeOriginal] = dt_str
        exif_bytes = piexif.dump(exif_dict)
        pil_img.save(path, format="JPEG", quality=quality, exif=exif_bytes)
    else:
        pil_img.save(path, format="JPEG", quality=quality)


def generate_images(rng: np.random.Generator) -> list[np.ndarray]:
    """Generate the 12 synthetic 640x384 fixture images + bench 1920x1080 image."""
    img_dir = FIXTURES_DIR / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    frames_for_video: list[np.ndarray] = []

    base_time = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)

    # 4 pothole images (01 & 02 with EXIF GPS in Sao Paulo)
    for i in range(1, 5):
        img = _make_asphalt_base(rng)
        img = _draw_pothole(img, 260 + i * 25, 250 + i * 10, 40 + i * 3, 24 + i * 2)
        gps = (-23.5614 - i * 0.0001, -46.6565 + i * 0.0001, 125.5) if i <= 2 else None
        _save_jpeg(
            img,
            img_dir / f"synthetic_pothole_{i:02d}.jpg",
            gps=gps,
            captured_at=base_time + timedelta(seconds=i * 2) if gps else None,
        )
        frames_for_video.append(img)

    # 4 crack images
    for i in range(1, 5):
        img = _make_asphalt_base(rng)
        pts = [(160 + i * 30, 190), (175 + i * 30, 250), (165 + i * 30, 310), (180 + i * 30, 360)]
        img = _draw_crack(img, pts)
        _save_jpeg(img, img_dir / f"synthetic_crack_{i:02d}.jpg")
        frames_for_video.append(img)

    # 2 clean images
    for i in range(1, 3):
        img = _make_asphalt_base(rng)
        _save_jpeg(img, img_dir / f"synthetic_clean_{i:02d}.jpg")
        frames_for_video.append(img)

    # 2 blurred images (Gaussian sigma=6)
    for i in range(1, 3):
        img = _make_asphalt_base(rng)
        blurred = cv2.GaussianBlur(img, (0, 0), sigmaX=6.0, sigmaY=6.0)
        _save_jpeg(blurred, img_dir / f"synthetic_blur_{i:02d}.jpg")

    # 1920x1080 benchmark image (gitignored)
    bench_img = _make_asphalt_base(rng, width=1920, height=1080)
    bench_img = _draw_pothole(bench_img, 880, 740, 120, 68)
    _save_jpeg(bench_img, DEMO_DIR / "bench_1920x1080.jpg", quality=88)

    return frames_for_video


def generate_video_and_gpx(frames: list[np.ndarray]) -> None:
    """Generate 10s synthetic video (10 fps, 640x384) and matching 30-point GPX track."""
    video_path = FIXTURES_DIR / "video" / "drive_10s.mp4"
    video_path.parent.mkdir(parents=True, exist_ok=True)
    fps = 10
    total_frames = 100
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, float(fps), (640, 384))
    if not writer.isOpened():
        raise RuntimeError(f"Failed to open VideoWriter for {video_path}")
    try:
        for idx in range(total_frames):
            src = frames[(idx // 10) % len(frames)].copy()
            # Overlay frame counter so each sampled frame has a distinct hash
            cv2.putText(
                src,
                f"F{idx:03d}",
                (16, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (230, 230, 230),
                2,
            )
            writer.write(src)
    finally:
        writer.release()

    # 30-point GPX track covering 10 seconds along ~90 meters in Sao Paulo
    gpx_path = FIXTURES_DIR / "gpx" / "track_small.gpx"
    gpx_path.parent.mkdir(parents=True, exist_ok=True)
    start_time = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
    start_lat, start_lon = -23.561414, -46.656571
    # ~90 m southeast: dlat ~ -0.00057, dlon ~ +0.00062
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="asfalto-fixtures" xmlns="http://www.topografix.com/GPX/1/1">',
        "  <trk>",
        "    <name>drive_10s</name>",
        "    <trkseg>",
    ]
    n_points = 30
    for i in range(n_points):
        frac = i / (n_points - 1)
        lat = start_lat - 0.00057 * frac
        lon = start_lon + 0.00062 * frac
        ts = start_time + timedelta(seconds=10.0 * frac)
        ts_iso = ts.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        lines.append(f'      <trkpt lat="{lat:.6f}" lon="{lon:.6f}"><time>{ts_iso}</time></trkpt>')
    lines.extend(["    </trkseg>", "  </trk>", "</gpx>"])
    gpx_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_voc_xml(
    path: Path,
    filename: str,
    width: int,
    height: int,
    objects: list[tuple[str, int, int, int, int]],
) -> None:
    root = ET.Element("annotation")
    ET.SubElement(root, "filename").text = filename
    size = ET.SubElement(root, "size")
    ET.SubElement(size, "width").text = str(width)
    ET.SubElement(size, "height").text = str(height)
    ET.SubElement(size, "depth").text = "3"
    for name, xmin, ymin, xmax, ymax in objects:
        obj = ET.SubElement(root, "object")
        ET.SubElement(obj, "name").text = name
        bnd = ET.SubElement(obj, "bndbox")
        ET.SubElement(bnd, "xmin").text = str(xmin)
        ET.SubElement(bnd, "ymin").text = str(ymin)
        ET.SubElement(bnd, "xmax").text = str(xmax)
        ET.SubElement(bnd, "ymax").text = str(ymax)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def generate_rdd_and_voc_samples(rng: np.random.Generator) -> None:
    """Generate VOC XML samples and a mini RDD2022 directory tree for converter tests."""
    voc_dir = FIXTURES_DIR / "voc"
    voc_dir.mkdir(parents=True, exist_ok=True)
    rdd_root = FIXTURES_DIR / "rdd_sample"

    samples = [
        ("Japan", "Japan_000001", [("D00", 80, 180, 140, 340), ("D40", 300, 220, 410, 290)]),
        ("Japan", "Japan_000002", [("D10", 120, 210, 360, 240), ("D43", 50, 280, 180, 360)]),
        ("Japan", "Japan_000003", [("D43", 100, 200, 220, 310)]),  # only dropped -> remove image
        ("India", "India_000001", [("D20", 180, 200, 420, 350)]),
        ("India", "India_000002", []),  # clean negative image -> keep
    ]

    for idx, (country, stem, objs) in enumerate(samples):
        img = _make_asphalt_base(rng)
        img_name = f"{stem}.jpg"
        img_path = rdd_root / country / "train" / "images" / img_name
        xml_path = rdd_root / country / "train" / "annotations" / "xmls" / f"{stem}.xml"
        _save_jpeg(img, img_path, quality=80)
        _write_voc_xml(xml_path, img_name, 640, 384, objs)
        if idx < 3:
            _write_voc_xml(voc_dir / f"{stem}.xml", img_name, 640, 384, objs)


def generate_br_dnit_samples(rng: np.random.Generator) -> None:
    """Generate 3 BR-DNIT style samples (RGB image + road/crack/pothole binary PNG masks)."""
    br_root = FIXTURES_DIR / "br_dnit_sample"
    masks_dir = FIXTURES_DIR / "masks"
    for d in [br_root / "images", br_root / "masks", masks_dir]:
        d.mkdir(parents=True, exist_ok=True)

    width, height = 320, 200
    for i in range(1, 4):
        stem = f"br_sample_{i:04d}"
        img = _make_asphalt_base(rng, width=width, height=height)
        _save_jpeg(img, br_root / "images" / f"{stem}.jpg", quality=82)

        road = np.zeros((height, width), dtype=np.uint8)
        road[height // 2 :, :] = 255

        crack = np.zeros((height, width), dtype=np.uint8)
        # Two nearby crack segments that 5x5 dilation merges into one connected component
        cv2.line(crack, (50 + i * 10, 120), (52 + i * 10, 150), 255, 2)
        cv2.line(crack, (52 + i * 10, 153), (54 + i * 10, 180), 255, 2)
        # Tiny 1-pixel noise (< 0.05% of 64000 = 32 px) that must be filtered out
        crack[10, 10] = 255

        pothole = np.zeros((height, width), dtype=np.uint8)
        # Pothole overlapping both road and crack to verify pixel priority pothole > crack > road
        cv2.ellipse(pothole, (180 + i * 15, 145), (24, 14), 0, 0, 360, 255, -1)
        cv2.line(crack, (165 + i * 15, 145), (195 + i * 15, 145), 255, 2)

        cv2.imwrite(str(br_root / "masks" / f"{stem}_road.png"), road)
        cv2.imwrite(str(br_root / "masks" / f"{stem}_crack.png"), crack)
        cv2.imwrite(str(br_root / "masks" / f"{stem}_pothole.png"), pothole)

        if i == 1:
            cv2.imwrite(str(masks_dir / "sample_road.png"), road)
            cv2.imwrite(str(masks_dir / "sample_crack.png"), crack)
            cv2.imwrite(str(masks_dir / "sample_pothole.png"), pothole)


def _build_dummy_detector(path: Path) -> None:
    """Build a canonical ONNX detector returning deterministic constant boxes/scores/labels."""
    path.parent.mkdir(parents=True, exist_ok=True)
    inp = helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, 384, 640])
    out_boxes = helper.make_tensor_value_info("boxes", TensorProto.FLOAT, [1, 2, 4])
    out_scores = helper.make_tensor_value_info("scores", TensorProto.FLOAT, [1, 2])
    out_labels = helper.make_tensor_value_info("labels", TensorProto.INT64, [1, 2])

    # Keep input referenced via zero-scaled mean so ORT validates shape without heavy ops
    zero_val = numpy_helper.from_array(np.array(0.0, dtype=np.float32), name="zero_scale")
    boxes_init = numpy_helper.from_array(
        np.array([[[0.35, 0.60, 0.55, 0.80], [0.15, 0.55, 0.25, 0.85]]], dtype=np.float32),
        name="const_boxes",
    )
    scores_init = numpy_helper.from_array(
        np.array([[0.78, 0.52]], dtype=np.float32),
        name="const_scores",
    )
    labels_init = numpy_helper.from_array(
        np.array([[3, 0]], dtype=np.int64),  # pothole, crack_longitudinal
        name="const_labels",
    )

    nodes = [
        helper.make_node("ReduceMean", ["images"], ["img_mean"], keepdims=0),
        helper.make_node("Mul", ["img_mean", "zero_scale"], ["zero_term"]),
        helper.make_node("Add", ["const_boxes", "zero_term"], ["boxes"]),
        helper.make_node("Add", ["const_scores", "zero_term"], ["scores"]),
        helper.make_node("Identity", ["const_labels"], ["labels"]),
    ]

    graph = helper.make_graph(
        nodes,
        "dummy_canonical_detector",
        [inp],
        [out_boxes, out_scores, out_labels],
        initializer=[zero_val, boxes_init, scores_init, labels_init],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 9
    onnx.checker.check_model(model)
    onnx.save(model, str(path))


def generate_dummy_onnx() -> None:
    """Create canonical dummy ONNX detector plus model cards."""
    onnx_root = FIXTURES_DIR / "onnx"
    det_dir = onnx_root / "detector"

    det_path = det_dir / "model.onnx"
    _build_dummy_detector(det_path)

    # Also write top-level aliases matching Section 5.3 diagram
    _build_dummy_detector(onnx_root / "dummy_detector.onnx")

    det_card = {
        "name": "asfalto-detector",
        "task": "detection",
        "family": "canonical",
        "version": "0.1.0-fixture",
        "license": "Apache-2.0",
        "weights_origin": "synthetic-ci-fixture",
        "classes": [
            "crack_longitudinal",
            "crack_transverse",
            "crack_alligator",
            "pothole",
        ],
        "input_size": [384, 640],
        "input_name": "images",
        "normalize_mean": [0.485, 0.456, 0.406],
        "normalize_std": [0.229, 0.224, 0.225],
        "resize_mode": "stretch",
        "opset": 17,
        "precision": "fp32",
        "score_threshold": 0.35,
        "metrics": {"val_map50": 0.0},
        "dataset_manifest_sha256": "0" * 64,
        "git_sha": "fixture",
        "onnx_sha256": _sha256_file(det_path),
    }
    (det_dir / "model_card.json").write_text(
        json.dumps(det_card, indent=2) + "\n", encoding="utf-8"
    )
    (onnx_root / "model_card.json").write_text(
        json.dumps(det_card, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    """Entry point to deterministically regenerate all CI fixtures."""
    rng = np.random.default_rng(0)
    frames = generate_images(rng)
    generate_video_and_gpx(frames)
    generate_rdd_and_voc_samples(rng)
    generate_br_dnit_samples(rng)
    generate_dummy_onnx()

    total_bytes = sum(p.stat().st_size for p in FIXTURES_DIR.rglob("*") if p.is_file())
    mb = total_bytes / (1024 * 1024)
    if math.ceil(mb) > 5:
        raise RuntimeError(f"Fixtures exceeded 5 MB limit: {mb:.2f} MB")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logger.info("Fixtures generated in %s (%.2f MB total).", FIXTURES_DIR, mb)


if __name__ == "__main__":
    main()
