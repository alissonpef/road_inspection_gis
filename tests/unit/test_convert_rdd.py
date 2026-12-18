"""Unit tests for RDD2022 VOC XML -> canonical COCO converter."""

from __future__ import annotations

from pathlib import Path

from asfalto.data.classmap import load_class_map
from asfalto.data.convert_rdd import convert_rdd_dataset, parse_voc_xml


def test_parse_voc_drops_unmapped_and_tracks_count(fixtures_dir: Path, configs_dir: Path) -> None:
    """XML with D10 + D43 keeps D10 and records dropped_count=1; XML with only D43 is dropped."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    xml_mixed = fixtures_dir / "voc" / "Japan_000002.xml"
    parsed_mixed = parse_voc_xml(xml_mixed, cmap)
    assert len(parsed_mixed.boxes) == 1
    assert parsed_mixed.boxes[0][0] == 1  # crack_transverse
    assert parsed_mixed.dropped_count == 1
    assert parsed_mixed.keep_image is True

    xml_only_dropped = fixtures_dir / "voc" / "Japan_000003.xml"
    parsed_drop = parse_voc_xml(xml_only_dropped, cmap)
    assert len(parsed_drop.boxes) == 0
    assert parsed_drop.dropped_count == 1
    assert parsed_drop.keep_image is False


def test_convert_rdd_sample_dataset(fixtures_dir: Path, configs_dir: Path, tmp_path: Path) -> None:
    """Full conversion on rdd_sample fixture removes dropped-only image and keeps true negative."""
    cmap = load_class_map(configs_dir / "classes.yaml")
    out_coco = tmp_path / "rdd_sample.json"
    coco, file_index = convert_rdd_dataset(
        fixtures_dir / "rdd_sample",
        out_coco,
        countries=["Japan", "India"],
        class_map=cmap,
    )
    assert out_coco.exists()
    # 5 raw images: Japan_000003 (only D43) removed -> 4 images kept (including India_000002 clean)
    assert len(coco["images"]) == 4
    assert len(file_index) == 4
    kept_names = {img["file_name"] for img in coco["images"]}
    assert "Japan/Japan_000003.jpg" not in kept_names
    assert "India/India_000002.jpg" in kept_names
    assert len(coco["annotations"]) == 4
    cat_ids = {ann["category_id"] for ann in coco["annotations"]}
    assert cat_ids == {0, 1, 2, 3}
