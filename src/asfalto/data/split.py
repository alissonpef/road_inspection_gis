"""Deterministic anti-leakage dataset splitting with pHash grouping."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import logging
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import imagehash
import numpy as np
import yaml
from PIL import Image

from .coco import filter_coco_by_filenames, read_coco_json, write_coco_json
from .manifest import build_split_manifest, write_split_manifest

logger = logging.getLogger(__name__)
_PARALLEL_HASH_MIN_ITEMS = 100
_HASH_WORKERS = 8
_RATIO_SUM_TOLERANCE = 1e-6


@dataclass(frozen=True)
class SplitItem:
    """Image record eligible for anti-leakage group splitting."""

    file_name: str
    path: Path
    stratum: str = "default"


@dataclass(frozen=True)
class SplitPipelineConfig:
    """Parameters governing an anti-leakage split pipeline run."""

    dataset: str
    coco_path: Path
    file_index: dict[str, Path]
    splits_dir: Path
    processed_dir: Path
    seed: int = 42
    phash_threshold: int = 6
    contiguous_block_size: int | None = None
    ratios: tuple[float, float, float] = (0.8, 0.1, 0.1)


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if ra < rb:
            self.parent[rb] = ra
        else:
            self.parent[ra] = rb


def compute_phash(image_path: Path) -> imagehash.ImageHash:
    """Compute 64-bit perceptual hash (pHash) of an image."""
    with Image.open(image_path) as im:
        return imagehash.phash(im.convert("RGB"), hash_size=8)


def _compute_hashes(items: list[SplitItem]) -> list[imagehash.ImageHash]:
    if len(items) > _PARALLEL_HASH_MIN_ITEMS:
        with concurrent.futures.ThreadPoolExecutor(max_workers=_HASH_WORKERS) as pool:
            return list(pool.map(compute_phash, (item.path for item in items)))
    return [compute_phash(item.path) for item in items]


def _merge_near_duplicate_hashes(
    uf: _UnionFind,
    strat_reps: list[tuple[int, imagehash.ImageHash]],
    phash_threshold: int,
    popcount_lut: np.ndarray[Any, np.dtype[np.uint8]],
) -> None:
    m = len(strat_reps)
    if m <= 1:
        return
    indices = [r[0] for r in strat_reps]
    bits = np.stack([r[1].hash.astype(np.uint8).ravel() for r in strat_reps], axis=0)
    packed = np.packbits(bits, axis=1)
    for i in range(m - 1):
        xor = np.bitwise_xor(packed[i + 1 :], packed[i])
        dists = popcount_lut[xor].sum(axis=1)
        matches = np.nonzero(dists <= phash_threshold)[0]
        idx_i = indices[i]
        for offset in matches:
            uf.union(idx_i, indices[i + 1 + int(offset)])


def group_anti_leakage(
    items: list[SplitItem],
    *,
    phash_threshold: int = 6,
    contiguous_block_size: int | None = None,
) -> list[list[SplitItem]]:
    """Group items so near-duplicates (pHash Hamming <= threshold) stay in the same split."""
    ordered = sorted(items, key=lambda x: x.file_name)
    n = len(ordered)
    if n == 0:
        return []

    uf = _UnionFind(n)
    if contiguous_block_size and contiguous_block_size > 1:
        for i in range(n):
            uf.union((i // contiguous_block_size) * contiguous_block_size, i)

    hashes = _compute_hashes(ordered)
    by_hash: dict[str, list[int]] = defaultdict(list)
    for idx, h in enumerate(hashes):
        by_hash[str(h)].append(idx)

    by_stratum: dict[str, list[tuple[int, imagehash.ImageHash]]] = defaultdict(list)
    for idxs in by_hash.values():
        first = idxs[0]
        for other in idxs[1:]:
            if ordered[first].stratum == ordered[other].stratum:
                uf.union(first, other)
        by_stratum[ordered[first].stratum].append((first, hashes[first]))

    popcount_lut = np.array([bin(b).count("1") for b in range(256)], dtype=np.uint8)
    for strat_reps in by_stratum.values():
        _merge_near_duplicate_hashes(uf, strat_reps, phash_threshold, popcount_lut)

    clusters: dict[int, list[SplitItem]] = defaultdict(list)
    for idx, item in enumerate(ordered):
        clusters[uf.find(idx)].append(item)
    return [clusters[k] for k in sorted(clusters)]


def assign_groups_to_splits(
    groups: list[list[SplitItem]],
    *,
    ratios: tuple[float, float, float] = (0.8, 0.1, 0.1),
    seed: int = 42,
) -> dict[str, list[SplitItem]]:
    """Deterministically assign anti-leakage groups to train/val/test preserving strata."""
    train_r, val_r, test_r = ratios
    if abs(train_r + val_r + test_r - 1.0) > _RATIO_SUM_TOLERANCE:
        raise ValueError(f"Split ratios must sum to 1.0, got {ratios}")

    rng = np.random.default_rng(seed)
    by_stratum: dict[str, list[list[SplitItem]]] = defaultdict(list)
    for grp in groups:
        by_stratum[grp[0].stratum].append(grp)

    splits: dict[str, list[SplitItem]] = {"train": [], "val": [], "test": []}
    for stratum in sorted(by_stratum):
        strat_groups = sorted(by_stratum[stratum], key=lambda g: g[0].file_name)
        perm = rng.permutation(len(strat_groups))
        shuffled = [strat_groups[int(i)] for i in perm]

        n_total = sum(len(g) for g in shuffled)
        targets = {"train": n_total * train_r, "val": n_total * val_r, "test": n_total * test_r}
        counts = {"train": 0, "val": 0, "test": 0}
        for grp in shuffled:
            best = max(
                ("train", "val", "test"),
                key=lambda s: (targets[s] - counts[s]) / max(targets[s], 1e-6),
            )
            splits[best].extend(grp)
            counts[best] += len(grp)

    for split_items in splits.values():
        split_items.sort(key=lambda x: x.file_name)
    return splits


def _write_split_outputs(
    cfg: SplitPipelineConfig,
    coco: dict[str, Any],
    assigned: dict[str, list[SplitItem]],
) -> None:
    cat_names = {int(c["id"]): str(c["name"]) for c in coco["categories"]}
    stats: dict[str, Any] = {"dataset": cfg.dataset, "splits": {}}
    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    for split_name, split_items in assigned.items():
        sub_coco = filter_coco_by_filenames(coco, {it.file_name for it in split_items})
        write_coco_json(sub_coco, cfg.processed_dir / f"{split_name}.json")
        if cfg.dataset == "br_dnit" and split_name == "test":
            write_coco_json(sub_coco, cfg.processed_dir / "test_det_super.json")

        per_class: dict[str, int] = defaultdict(int)
        for ann in sub_coco["annotations"]:
            per_class[cat_names.get(int(ann["category_id"]), str(ann["category_id"]))] += 1
        per_country: dict[str, int] = defaultdict(int)
        for img in sub_coco["images"]:
            per_country[str(img.get("country", "unknown"))] += 1
        stats["splits"][split_name] = {
            "n_images": len(sub_coco["images"]),
            "n_annotations": len(sub_coco["annotations"]),
            "per_class": dict(per_class),
            "per_country": dict(per_country),
        }

    (cfg.processed_dir / "stats.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf-8"
    )


def run_split_pipeline(cfg: SplitPipelineConfig) -> dict[str, Any]:
    """Run full anti-leakage split, write manifests, per-split COCO JSONs, and stats.json."""
    coco = read_coco_json(cfg.coco_path)
    items = [
        SplitItem(
            file_name=img["file_name"],
            path=cfg.file_index[img["file_name"]],
            stratum=str(img.get("country", "default")),
        )
        for img in coco["images"]
        if img["file_name"] in cfg.file_index
    ]
    groups = group_anti_leakage(
        items,
        phash_threshold=cfg.phash_threshold,
        contiguous_block_size=cfg.contiguous_block_size,
    )
    assigned = assign_groups_to_splits(groups, ratios=cfg.ratios, seed=cfg.seed)
    manifest = build_split_manifest(
        dataset=cfg.dataset,
        seed=cfg.seed,
        splits={k: [(it.file_name, it.path) for it in v] for k, v in assigned.items()},
        extra={
            "phash_hamming_threshold": cfg.phash_threshold,
            "contiguous_block_size": cfg.contiguous_block_size,
            "n_groups": len(groups),
        },
    )
    write_split_manifest(manifest, cfg.splits_dir)
    _write_split_outputs(cfg, coco, assigned)
    logger.info("Split complete for %s: manifest written to %s", cfg.dataset, cfg.splits_dir)
    return manifest


def _resolve_file_index(raw_dir: Path, coco: dict[str, Any]) -> dict[str, Path]:
    file_index: dict[str, Path] = {}
    for img in coco["images"]:
        fname = str(img["file_name"])
        country_prefix = fname.split("/", maxsplit=1)[0]
        candidates = [
            raw_dir / fname,
            raw_dir / "images" / fname,
            raw_dir / country_prefix / "train" / "images" / Path(fname).name,
        ]
        found = next((c for c in candidates if c.exists()), None)
        if found is not None:
            file_index[fname] = found.resolve()
    return file_index


def main() -> None:
    """CLI entrypoint for dataset anti-leakage splitting."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Run anti-leakage split from a data config YAML.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--coco", type=Path, required=True)
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    coco = read_coco_json(args.coco)
    ratios_cfg = cfg["ratios"]
    run_split_pipeline(
        SplitPipelineConfig(
            dataset=str(cfg["dataset"]),
            coco_path=args.coco,
            file_index=_resolve_file_index(Path(cfg["raw_dir"]), coco),
            splits_dir=Path(cfg["splits_dir"]),
            processed_dir=Path(cfg["processed_dir"]),
            seed=int(cfg.get("seed", 42)),
            phash_threshold=int(cfg.get("phash_hamming_threshold", 6)),
            contiguous_block_size=cfg.get("contiguous_block_size"),
            ratios=(
                float(ratios_cfg["train"]),
                float(ratios_cfg["val"]),
                float(ratios_cfg["test"]),
            ),
        )
    )


if __name__ == "__main__":
    main()
