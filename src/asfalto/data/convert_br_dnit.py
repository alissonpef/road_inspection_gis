"""Convert BR-DNIT binary masks to COCO bounding boxes by superclass."""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from .classmap import DEFAULT_CLASSES_CONFIG, ClassMap, load_class_map
from .coco import build_coco_dataset, write_coco_json
from .masks import mask_to_bboxes

logger = logging.getLogger(__name__)
_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
_MASK_SUFFIXES = ("_road", "_crack", "_pothole")


def _read_binary_mask(path: Path | None, shape: tuple[int, int]) -> NDArray[np.uint8]:
    if path is None or not path.exists():
        return np.zeros(shape, dtype=np.uint8)
    raw = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if raw is None:
        return np.zeros(shape, dtype=np.uint8)
    if raw.shape != shape:
        raw = cv2.resize(raw, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
    return np.asarray(raw, dtype=np.uint8)


def _locate_mask(masks_dir: Path, stem: str, kind: str) -> Path | None:
    """Locate a binary mask file across common BR-DNIT / Mendeley naming layouts."""
    candidates = [
        masks_dir / f"{stem}_{kind}.png",
        masks_dir / kind / f"{stem}.png",
        masks_dir / f"{kind}s" / f"{stem}.png",
        masks_dir / f"{stem}_{kind}.jpg",
    ]
    return next((c for c in candidates if c.exists()), None)


@dataclass(frozen=True)
class _MaskAnnotationSpec:
    img_id: int
    cat_id: int
    is_crack: bool
    min_area_ratio: float
    crack_dilation_kernel: int


def _append_mask_annotations(
    coco_annotations: list[dict[str, Any]],
    mask: NDArray[np.uint8],
    ann_id_start: int,
    spec: _MaskAnnotationSpec,
) -> int:
    ann_id = ann_id_start
    for x, y, bw, bh, area in mask_to_bboxes(
        mask,
        is_crack=spec.is_crack,
        min_area_ratio=spec.min_area_ratio,
        crack_dilation_kernel=spec.crack_dilation_kernel,
    ):
        coco_annotations.append(
            {
                "id": ann_id,
                "image_id": spec.img_id,
                "category_id": spec.cat_id,
                "bbox": [float(x), float(y), float(bw), float(bh)],
                "area": float(area),
                "iscrowd": 0,
            }
        )
        ann_id += 1
    return ann_id


def _iter_source_images(images_dir: Path) -> list[Path]:
    return sorted(
        p
        for p in images_dir.iterdir()
        if p.is_file()
        and p.suffix.lower() in _IMAGE_SUFFIXES
        and not p.stem.endswith(_MASK_SUFFIXES)
    )


def convert_br_dnit_dataset(
    raw_root: Path,
    out_dir: Path,
    *,
    class_map: ClassMap | None = None,
    min_area_ratio: float = 0.0005,
    crack_dilation_kernel: int = 5,
) -> tuple[dict[str, Any], dict[str, Path]]:
    """Convert BR-DNIT images + binary masks into COCO bounding boxes by superclass."""
    cmap = class_map or load_class_map(DEFAULT_CLASSES_CONFIG)
    images_dir = raw_root / "images" if (raw_root / "images").exists() else raw_root
    masks_dir = raw_root / "masks" if (raw_root / "masks").exists() else raw_root

    crack_id = cmap.super_class_id("crack")
    pothole_id = cmap.super_class_id("pothole")
    coco_images: list[dict[str, Any]] = []
    coco_annotations: list[dict[str, Any]] = []
    file_index: dict[str, Path] = {}
    img_id, ann_id = 1, 1

    for img_path in _iter_source_images(images_dir):
        bgr = cv2.imread(str(img_path))
        if bgr is None:
            logger.warning("Skipping unreadable image: %s", img_path)
            continue
        h, w = bgr.shape[:2]
        coco_images.append(
            {"id": img_id, "file_name": img_path.name, "width": w, "height": h, "country": "Brazil"}
        )
        file_index[img_path.name] = img_path.resolve()

        crack_mask = _read_binary_mask(_locate_mask(masks_dir, img_path.stem, "crack"), (h, w))
        pothole_mask = _read_binary_mask(_locate_mask(masks_dir, img_path.stem, "pothole"), (h, w))
        ann_id = _append_mask_annotations(
            coco_annotations,
            crack_mask,
            ann_id,
            _MaskAnnotationSpec(
                img_id=img_id,
                cat_id=crack_id,
                is_crack=True,
                min_area_ratio=min_area_ratio,
                crack_dilation_kernel=crack_dilation_kernel,
            ),
        )
        ann_id = _append_mask_annotations(
            coco_annotations,
            pothole_mask,
            ann_id,
            _MaskAnnotationSpec(
                img_id=img_id,
                cat_id=pothole_id,
                is_crack=False,
                min_area_ratio=min_area_ratio,
                crack_dilation_kernel=1,
            ),
        )
        img_id += 1

    coco = build_coco_dataset(
        images=coco_images,
        annotations=coco_annotations,
        categories=cmap.coco_super_categories(),
        description="BR-DNIT detection by superclass",
        license_name="CC BY 4.0",
    )
    write_coco_json(coco, out_dir / "annotations_super.json")
    logger.info(
        "Converted BR-DNIT: %d images, %d super-class bboxes.",
        len(coco_images),
        len(coco_annotations),
    )
    return coco, file_index


def main() -> None:
    """CLI entrypoint for BR-DNIT conversion."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Convert BR-DNIT binary masks to PNG + COCO.")
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--classes-config", type=Path, default=DEFAULT_CLASSES_CONFIG)
    args = parser.parse_args()

    cmap = load_class_map(args.classes_config)
    convert_br_dnit_dataset(args.raw_dir, args.out_dir, class_map=cmap)


if __name__ == "__main__":
    main()
