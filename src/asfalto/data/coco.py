"""Canonical COCO JSON serialization and validation helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_coco_dataset(
    *,
    images: list[dict[str, Any]],
    annotations: list[dict[str, Any]],
    categories: list[dict[str, Any]],
    description: str = "asfalto canonical COCO dataset",
    license_name: str = "CC BY-SA 4.0",
) -> dict[str, Any]:
    """Assemble a standard COCO detection dictionary."""
    return {
        "info": {
            "description": description,
            "version": "1.0",
        },
        "licenses": [{"id": 1, "name": license_name}],
        "images": images,
        "annotations": annotations,
        "categories": categories,
    }


def write_coco_json(coco: dict[str, Any], path: Path) -> Path:
    """Write a COCO dataset dictionary deterministically to JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(coco, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return path


def read_coco_json(path: Path) -> dict[str, Any]:
    """Read and minimally validate a COCO JSON file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("images", "annotations", "categories"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Invalid COCO JSON at {path}: missing list key '{key}'")
    return dict(data)


def filter_coco_by_filenames(coco: dict[str, Any], filenames: set[str]) -> dict[str, Any]:
    """Return a COCO subset containing only images whose file_name is in `filenames`."""
    kept_images = [img for img in coco["images"] if img["file_name"] in filenames]
    kept_ids = {img["id"] for img in kept_images}
    kept_annotations = [ann for ann in coco["annotations"] if ann["image_id"] in kept_ids]
    return {
        "info": coco.get("info", {}),
        "licenses": coco.get("licenses", []),
        "images": kept_images,
        "annotations": kept_annotations,
        "categories": coco["categories"],
    }
