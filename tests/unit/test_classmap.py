"""Unit tests for canonical class mapping (PRD Section 3.3)."""

from __future__ import annotations

from pathlib import Path

from asfalto.data.classmap import load_class_map


def test_rdd_d00_maps_to_crack_longitudinal(configs_dir: Path) -> None:
    """D00 from RDD2022 maps to canonical crack_longitudinal (id=0, super=crack)."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    entry = cmap.map_label("rdd2022", "D00")
    assert entry is not None
    assert entry.id == 0
    assert entry.name == "crack_longitudinal"
    assert entry.super_class == "crack"
    assert entry.isp_weight == 1.0


def test_rdd_d43_is_dropped(configs_dir: Path) -> None:
    """Unmapped RDD2022 classes like D43/D44/D50 return None and are dropped."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    assert cmap.map_label("rdd2022", "D43") is None
    assert cmap.map_label("rdd2022", "D44") is None
    assert cmap.map_label("rdd2022", "D50") is None


def test_patch_disabled_by_default(configs_dir: Path) -> None:
    """Class `patch` is disabled in MVP (R-11) and excluded from active COCO categories."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    active_names = [c["name"] for c in cmap.coco_categories()]
    assert active_names == [
        "crack_longitudinal",
        "crack_transverse",
        "crack_alligator",
        "pothole",
    ]
    assert "patch" not in active_names
