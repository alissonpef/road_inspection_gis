"""Convert RDD2022 PASCAL VOC XML annotations to canonical COCO JSON."""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as ET
from PIL import Image

from .classmap import DEFAULT_CLASSES_CONFIG, ClassMap, load_class_map
from .coco import build_coco_dataset, write_coco_json

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedVocAnnotation:
    """Result of parsing one VOC XML file under canonical mapping rules."""

    filename: str
    width: int
    height: int
    boxes: list[tuple[int, float, float, float, float]]
    dropped_count: int

    @property
    def keep_image(self) -> bool:
        """Keep if >= 1 mapped box OR image had zero original annotations."""
        return len(self.boxes) > 0 or self.dropped_count == 0


def _resolve_dimensions(
    root: Element,
    image_path: Path | None,
) -> tuple[int, int]:
    size_el = root.find("size")
    width = int(float(size_el.findtext("width", "0"))) if size_el is not None else 0
    height = int(float(size_el.findtext("height", "0"))) if size_el is not None else 0
    if (width <= 0 or height <= 0) and image_path is not None and image_path.exists():
        with Image.open(image_path) as im:
            width, height = im.size
    return width, height


def _parse_voc_box(
    obj: Element,
    width: int,
    height: int,
) -> tuple[float, float, float, float] | None:
    bnd = obj.find("bndbox")
    if bnd is None:
        return None
    xmin = max(0.0, float(bnd.findtext("xmin", "0")))
    ymin = max(0.0, float(bnd.findtext("ymin", "0")))
    xmax = float(bnd.findtext("xmax", "0"))
    ymax = float(bnd.findtext("ymax", "0"))
    if width > 0:
        xmax = min(float(width), xmax)
    if height > 0:
        ymax = min(float(height), ymax)
    bw, bh = xmax - xmin, ymax - ymin
    return (xmin, ymin, bw, bh) if (bw > 0 and bh > 0) else None


def parse_voc_xml(
    xml_path: Path,
    class_map: ClassMap,
    *,
    dataset_key: str = "rdd2022",
    image_path: Path | None = None,
) -> ParsedVocAnnotation:
    """Parse a single PASCAL VOC XML file and apply canonical class mapping."""
    root = ET.parse(xml_path).getroot()
    if root is None:
        raise ValueError(f"Empty XML root in {xml_path}")
    filename = (root.findtext("filename") or f"{xml_path.stem}.jpg").strip()
    width, height = _resolve_dimensions(root, image_path)

    boxes: list[tuple[int, float, float, float, float]] = []
    dropped_count = 0
    for obj in root.findall("object"):
        raw_name = (obj.findtext("name") or "").strip()
        entry = class_map.map_label(dataset_key, raw_name)
        if entry is None:
            dropped_count += 1
            continue
        parsed_box = _parse_voc_box(obj, width, height)
        if parsed_box is not None:
            boxes.append((entry.id, *parsed_box))

    return ParsedVocAnnotation(
        filename=filename,
        width=width,
        height=height,
        boxes=boxes,
        dropped_count=dropped_count,
    )


def _resolve_country_image(img_dir: Path, xml_path: Path, fallback_name: str) -> Path | None:
    cand = img_dir / f"{xml_path.stem}.jpg"
    if cand.exists():
        return cand
    alt = img_dir / fallback_name
    return alt if alt.exists() else None


def _collect_country_items(
    country_dir: Path,
    country: str,
    cmap: ClassMap,
) -> tuple[list[tuple[Path, ParsedVocAnnotation]], int]:
    xml_dir = country_dir / "train" / "annotations" / "xmls"
    img_dir = country_dir / "train" / "images"
    if not xml_dir.exists():
        logger.warning("Missing XML directory for %s: %s", country, xml_dir)
        return [], 0

    kept: list[tuple[Path, ParsedVocAnnotation]] = []
    removed = 0
    for xml_path in sorted(xml_dir.glob("*.xml")):
        candidate_img = img_dir / f"{xml_path.stem}.jpg"
        parsed = parse_voc_xml(xml_path, cmap, image_path=candidate_img)
        resolved = _resolve_country_image(img_dir, xml_path, parsed.filename)
        if resolved is None:
            logger.warning("Missing image for XML %s", xml_path)
            continue
        if not parsed.keep_image:
            removed += 1
            continue
        kept.append((resolved, parsed))
    return kept, removed


def convert_rdd_dataset(
    raw_root: Path,
    out_coco_path: Path,
    *,
    countries: list[str] | None = None,
    class_map: ClassMap | None = None,
) -> tuple[dict[str, Any], dict[str, Path]]:
    """Convert RDD2022 country folders into canonical COCO JSON."""
    cmap = class_map or load_class_map(DEFAULT_CLASSES_CONFIG)
    selected = countries or sorted(p.name for p in raw_root.iterdir() if p.is_dir())

    images: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []
    file_index: dict[str, Path] = {}
    img_id, ann_id, removed_images = 1, 1, 0

    for country in selected:
        if country == "China_Drone":
            logger.info("Skipping excluded aerial subset: %s", country)
            continue
        items, removed = _collect_country_items(raw_root / country, country, cmap)
        removed_images += removed
        for img_path, parsed in items:
            rel_name = f"{country}/{img_path.name}"
            images.append(
                {
                    "id": img_id,
                    "file_name": rel_name,
                    "width": parsed.width,
                    "height": parsed.height,
                    "country": country,
                }
            )
            file_index[rel_name] = img_path.resolve()
            for cat_id, x, y, w, h in parsed.boxes:
                annotations.append(
                    {
                        "id": ann_id,
                        "image_id": img_id,
                        "category_id": cat_id,
                        "bbox": [round(x, 2), round(y, 2), round(w, 2), round(h, 2)],
                        "area": round(w * h, 2),
                        "iscrowd": 0,
                    }
                )
                ann_id += 1
            img_id += 1

    coco = build_coco_dataset(
        images=images,
        annotations=annotations,
        categories=cmap.coco_categories(),
        description="RDD2022 canonical COCO dataset",
        license_name="CC BY-SA 4.0",
    )
    write_coco_json(coco, out_coco_path)
    logger.info(
        "Converted RDD2022: %d images, %d annotations (%d dropped-only images removed).",
        len(images),
        len(annotations),
        removed_images,
    )
    return coco, file_index


def main() -> None:
    """CLI entrypoint for RDD2022 conversion."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Convert RDD2022 VOC XML to canonical COCO JSON.")
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--countries", nargs="*", default=None)
    parser.add_argument("--classes-config", type=Path, default=DEFAULT_CLASSES_CONFIG)
    args = parser.parse_args()

    cmap = load_class_map(args.classes_config)
    convert_rdd_dataset(args.raw_dir, args.out, countries=args.countries, class_map=cmap)


if __name__ == "__main__":
    main()
