"""Validate processed datasets and split manifests."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .coco import read_coco_json
from .manifest import verify_manifest

logger = logging.getLogger(__name__)


def validate_dataset(
    dataset: str,
    *,
    splits_root: Path = Path("data/splits"),
    processed_root: Path = Path("data/processed"),
) -> dict[str, int]:
    """Validate manifest SHA-256, split disjointness, and per-split COCO files."""
    manifest_path = splits_root / dataset / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing split manifest: {manifest_path}")

    manifest = verify_manifest(manifest_path)
    counts: dict[str, int] = {}
    for split_name in ("train", "val", "test"):
        split_info = manifest["splits"].get(split_name)
        if not split_info or split_info["n_images"] <= 0:
            raise ValueError(f"Split '{split_name}' in {dataset} is empty or missing")
        coco_path = processed_root / dataset / f"{split_name}.json"
        if not coco_path.exists():
            raise FileNotFoundError(f"Missing processed COCO file: {coco_path}")
        coco = read_coco_json(coco_path)
        if len(coco["images"]) != split_info["n_images"]:
            raise ValueError(
                f"Image count mismatch in {dataset}/{split_name}: "
                f"manifest={split_info['n_images']} vs coco={len(coco['images'])}"
            )
        counts[split_name] = len(coco["images"])

    return counts


def main() -> None:
    """CLI entrypoint for dataset validation."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Validate processed dataset splits and manifests.")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--splits-root", type=Path, default=Path("data/splits"))
    parser.add_argument("--processed-root", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    try:
        counts = validate_dataset(
            args.dataset,
            splits_root=args.splits_root,
            processed_root=args.processed_root,
        )
    except (FileNotFoundError, ValueError, KeyError, OSError):
        logger.exception("Validation failed for %s", args.dataset)
        sys.exit(1)

    logger.info("Validated %s: %s", args.dataset, counts)
    sys.stdout.write("OK\n")


if __name__ == "__main__":
    main()
