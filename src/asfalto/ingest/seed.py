"""Seed synthetic demo inspection along a configured GeoJSON route."""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import httpx

from asfalto.config import get_settings
from asfalto.geo.synthetic import load_route_linestring, sample_route_points

logger = logging.getLogger(__name__)
DEFAULT_ROUTE_PATH = Path("configs/demo/route_demo.geojson")
DEFAULT_SAMPLES_DIR = Path("frontend/public/samples")


@dataclass(frozen=True)
class DemoSeedConfig:
    """Parameters controlling demo inspection seeding via the HTTP API."""

    api_url: str = "http://localhost:8000"
    n_frames: int | None = None
    spacing_m: float = 80.0
    route_path: Path = DEFAULT_ROUTE_PATH
    images_dir: Path = DEFAULT_SAMPLES_DIR
    api_key: str = ""
    inspection_name: str = "demo-real-samples"


def _make_unique_jpeg(src_path: Path, idx: int) -> bytes:
    """Stamp a tiny frame sequence marker so repeated fixture images have unique SHA-256 hashes."""
    img = cv2.imread(str(src_path))
    if img is None:
        raise FileNotFoundError(f"Could not read image: {src_path}")
    cv2.putText(
        img,
        f"D{idx:03d}",
        (12, 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (230, 230, 230),
        1,
    )
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if not ok:
        raise RuntimeError(f"Failed to encode JPEG for {src_path}")
    return buf.tobytes()


def seed_demo(cfg: DemoSeedConfig) -> str:
    """Create a demo inspection, upload sample frames, and finalize ISP + defects."""
    usable_images = sorted(
        p
        for p in cfg.images_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"} and "blur" not in p.name
    )
    if not usable_images:
        raise FileNotFoundError(f"No usable sample images found in {cfg.images_dir}")

    total_frames = cfg.n_frames if cfg.n_frames is not None else len(usable_images)
    route = load_route_linestring(cfg.route_path)
    points = sample_route_points(route, n_points=total_frames, spacing_m=cfg.spacing_m)

    headers = {"X-API-Key": cfg.api_key} if cfg.api_key else {}
    t0 = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)

    with httpx.Client(base_url=cfg.api_url, timeout=60.0) as client:
        resp = client.post(
            "/v1/inspections",
            json={
                "name": cfg.inspection_name,
                "source": "smartphone",
                "notes": "Real road samples (BR-DNIT & RDD2022) along demo route.",
            },
            headers=headers,
        )
        resp.raise_for_status()
        insp_id = str(resp.json()["id"])

        for idx, pt in enumerate(points):
            img_path = usable_images[idx % len(usable_images)]
            jpg_bytes = (
                img_path.read_bytes()
                if idx < len(usable_images)
                else _make_unique_jpeg(img_path, idx)
            )
            ts = (t0 + timedelta(seconds=idx * 15)).isoformat()
            up = client.post(
                f"/v1/inspections/{insp_id}/frames",
                data={
                    "lat": str(pt.lat),
                    "lon": str(pt.lon),
                    "heading_deg": str(pt.heading_deg or 0.0),
                    "captured_at": ts,
                    "geo_source": "synthetic",
                },
                files={"image": (img_path.name, jpg_bytes, "image/jpeg")},
                headers=headers,
            )
            up.raise_for_status()

        fin = client.post(f"/v1/inspections/{insp_id}/finalize", headers=headers)
        fin.raise_for_status()

    logger.info(
        "Seeded %s (%d frames): inspection_id=%s",
        cfg.inspection_name,
        total_frames,
        insp_id,
    )
    return insp_id


def main() -> None:
    """CLI entrypoint for seeding a demo inspection."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Populate API with sample inspection frames.")
    parser.add_argument("--api", default=settings.default_api_url)
    parser.add_argument("--n", type=int, default=None)
    parser.add_argument("--spacing-m", type=float, default=80.0)
    parser.add_argument("--route", type=Path, default=DEFAULT_ROUTE_PATH)
    parser.add_argument("--images-dir", type=Path, default=DEFAULT_SAMPLES_DIR)
    parser.add_argument("--name", default="demo-real-samples")
    parser.add_argument("--api-key", default=None)
    args = parser.parse_args()

    insp_id = seed_demo(
        DemoSeedConfig(
            api_url=args.api,
            n_frames=args.n,
            spacing_m=args.spacing_m,
            route_path=args.route,
            images_dir=args.images_dir,
            api_key=args.api_key if args.api_key is not None else settings.api_key,
            inspection_name=args.name,
        )
    )
    sys.stdout.write(f"inspection_id={insp_id} OK\n")


if __name__ == "__main__":
    main()
