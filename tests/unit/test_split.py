"""Unit tests for deterministic anti-leakage splitting and manifest validation."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from asfalto.data.classmap import load_class_map
from asfalto.data.convert_rdd import convert_rdd_dataset
from asfalto.data.manifest import verify_manifest
from asfalto.data.split import (
    SplitItem,
    SplitPipelineConfig,
    assign_groups_to_splits,
    group_anti_leakage,
    run_split_pipeline,
)
from asfalto.data.validate import validate_dataset


def _make_distinct_images(root: Path, n: int) -> list[SplitItem]:
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(123)
    items: list[SplitItem] = []
    for i in range(n):
        # Generate strongly distinct structural patterns so pHashes are far apart
        img = np.zeros((128, 128, 3), dtype=np.uint8)
        img[:] = rng.integers(20, 235, size=(128, 128, 3), dtype=np.uint8)
        for _ in range(6):
            p1 = (int(rng.integers(0, 128)), int(rng.integers(0, 128)))
            p2 = (int(rng.integers(0, 128)), int(rng.integers(0, 128)))
            color = tuple(int(c) for c in rng.integers(0, 255, size=3))
            cv2.rectangle(img, p1, p2, color, -1)
        fpath = root / f"img_{i:03d}.jpg"
        cv2.imwrite(str(fpath), img)
        items.append(SplitItem(file_name=fpath.name, path=fpath, stratum="Japan"))
    return items


def test_split_deterministic_seed42(tmp_path: Path) -> None:
    """Running group splitting twice with seed=42 produces identical train/val/test assignments."""
    items = _make_distinct_images(tmp_path / "imgs", 20)
    groups1 = group_anti_leakage(items, phash_threshold=6)
    splits1 = assign_groups_to_splits(groups1, ratios=(0.8, 0.1, 0.1), seed=42)

    groups2 = group_anti_leakage(list(reversed(items)), phash_threshold=6)
    splits2 = assign_groups_to_splits(groups2, ratios=(0.8, 0.1, 0.1), seed=42)

    for k in ("train", "val", "test"):
        assert [x.file_name for x in splits1[k]] == [x.file_name for x in splits2[k]]
        assert len(splits1[k]) > 0


def test_split_no_phash_leakage(tmp_path: Path) -> None:
    """Near-identical images (pHash Hamming <= 6) must always land in the same split."""
    img_dir = tmp_path / "dup_imgs"
    items = _make_distinct_images(img_dir, 12)

    # Create 4 near-duplicate variants of img_000 (slight brightness/pixel tweak)
    base_img = cv2.imread(str(items[0].path))
    assert base_img is not None
    dup_names = [items[0].file_name]
    for k in range(1, 5):
        tweaked = np.clip(base_img.astype(np.int16) + k, 0, 255).astype(np.uint8)
        dup_path = img_dir / f"img_000_dup_{k}.jpg"
        cv2.imwrite(str(dup_path), tweaked)
        items.append(SplitItem(file_name=dup_path.name, path=dup_path, stratum="Japan"))
        dup_names.append(dup_path.name)

    groups = group_anti_leakage(items, phash_threshold=6)
    splits = assign_groups_to_splits(groups, ratios=(0.7, 0.15, 0.15), seed=42)

    assigned_splits = {
        split_name
        for split_name, split_items in splits.items()
        if any(it.file_name in dup_names for it in split_items)
    }
    assert len(assigned_splits) == 1, f"Near-duplicates leaked across splits: {assigned_splits}"


def test_run_split_pipeline_and_validate(
    fixtures_dir: Path, configs_dir: Path, tmp_path: Path
) -> None:
    """Smoke-test full convert + split + manifest + validate pipeline on fixtures."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    processed_root = tmp_path / "processed"
    splits_root = tmp_path / "splits"
    coco_all = processed_root / "rdd2022_smoke" / "all.json"
    _coco, file_index = convert_rdd_dataset(
        fixtures_dir / "rdd_sample",
        coco_all,
        countries=["Japan", "India"],
        class_map=cmap,
    )
    manifest = run_split_pipeline(
        SplitPipelineConfig(
            dataset="rdd2022_smoke",
            coco_path=coco_all,
            file_index=file_index,
            splits_dir=splits_root / "rdd2022_smoke",
            processed_dir=processed_root / "rdd2022_smoke",
            seed=42,
            phash_threshold=6,
            ratios=(0.5, 0.25, 0.25),
        )
    )
    assert manifest["n_images"] == 4
    verified = verify_manifest(splits_root / "rdd2022_smoke" / "manifest.json")
    assert verified["manifest_sha256"] == manifest["manifest_sha256"]

    items = _make_distinct_images(tmp_path / "val_imgs", 10)
    coco_min = {
        "info": {},
        "licenses": [],
        "images": [
            {"id": i + 1, "file_name": it.file_name, "width": 128, "height": 128, "country": "BR"}
            for i, it in enumerate(items)
        ],
        "annotations": [],
        "categories": cmap.coco_categories(),
    }
    coco_min_path = processed_root / "smoke_ds" / "all.json"
    coco_min_path.parent.mkdir(parents=True, exist_ok=True)
    coco_min_path.write_text(json.dumps(coco_min), encoding="utf-8")
    run_split_pipeline(
        SplitPipelineConfig(
            dataset="smoke_ds",
            coco_path=coco_min_path,
            file_index={it.file_name: it.path for it in items},
            splits_dir=splits_root / "smoke_ds",
            processed_dir=processed_root / "smoke_ds",
            seed=42,
            phash_threshold=6,
            ratios=(0.7, 0.15, 0.15),
        )
    )
    counts = validate_dataset("smoke_ds", splits_root=splits_root, processed_root=processed_root)
    assert sum(counts.values()) == 10
    assert all(v > 0 for v in counts.values())
