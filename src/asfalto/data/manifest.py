"""Deterministic split manifest generation and SHA-256 verification (PRD Section 6.2)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    """Compute hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_manifest_sha256(payload: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 digest of a manifest payload (excluding its own hash)."""
    cleaned = {k: v for k, v in payload.items() if k != "manifest_sha256"}
    canonical = json.dumps(cleaned, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def build_split_manifest(
    *,
    dataset: str,
    seed: int,
    splits: dict[str, list[tuple[str, Path]]],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a manifest dictionary with per-file SHA-256 digests and overall manifest SHA-256."""
    split_entries: dict[str, dict[str, Any]] = {}
    total_images = 0
    for split_name, items in sorted(splits.items()):
        sorted_items = sorted(items, key=lambda x: x[0])
        files = [
            {"file_name": fname, "sha256": sha256_file(fpath)} for fname, fpath in sorted_items
        ]
        split_entries[split_name] = {
            "n_images": len(files),
            "files": files,
        }
        total_images += len(files)

    manifest: dict[str, Any] = {
        "dataset": dataset,
        "seed": seed,
        "n_images": total_images,
        "splits": split_entries,
    }
    if extra:
        manifest["extra"] = extra
    manifest["manifest_sha256"] = compute_manifest_sha256(manifest)
    return manifest


def write_split_manifest(manifest: dict[str, Any], out_dir: Path) -> Path:
    """Write `manifest.json` and `{train,val,test}.txt` files to `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for split_name, split_data in manifest["splits"].items():
        txt_path = out_dir / f"{split_name}.txt"
        lines = [item["file_name"] for item in split_data["files"]]
        txt_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def verify_manifest(manifest_path: Path) -> dict[str, Any]:
    """Load and verify a split manifest's internal SHA-256 digest and disjoint splits."""
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = data.get("manifest_sha256")
    actual = compute_manifest_sha256(data)
    if expected != actual:
        raise ValueError(
            f"Manifest SHA-256 mismatch at {manifest_path}: expected={expected}, actual={actual}"
        )
    seen: set[str] = set()
    for split_name, split_data in data.get("splits", {}).items():
        for entry in split_data.get("files", []):
            fname = entry["file_name"]
            if fname in seen:
                raise ValueError(f"Duplicate file across splits ({split_name}): {fname}")
            seen.add(fname)
    return dict(data)
