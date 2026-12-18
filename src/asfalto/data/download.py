"""Download RDD2022 and BR-DNIT datasets with SHA-256 verification."""

from __future__ import annotations

import argparse
import logging
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from .manifest import sha256_file

logger = logging.getLogger(__name__)
DEFAULT_SOURCES_FILE = Path("configs/sources.yaml")


def load_sources(path: Path = DEFAULT_SOURCES_FILE) -> dict[str, Any]:
    """Load dataset source registry YAML."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return dict(data)


def save_sources(data: dict[str, Any], path: Path = DEFAULT_SOURCES_FILE) -> None:
    """Persist updated SHA-256 digests and download timestamps."""
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def download_file(url: str, dest: Path, *, timeout_s: float = 120.0) -> Path:
    """Stream-download a file to disk."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=timeout_s) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                f.write(chunk)
    tmp.replace(dest)
    return dest


def _verify_or_record_sha256(
    registry: dict[str, Any],
    entry: dict[str, Any],
    source_key: str,
    target: Path,
    sources_path: Path,
) -> None:
    digest = sha256_file(target)
    expected = entry.get("sha256")
    if expected and expected != digest:
        raise ValueError(
            f"SHA-256 mismatch for {source_key}: expected={expected}, got={digest}. "
            f"Delete {target} and re-download."
        )
    if not expected:
        entry["sha256"] = digest
        entry["downloaded_at"] = datetime.now(UTC).isoformat()
        save_sources(registry, sources_path)
        logger.info("Recorded SHA-256 for %s: %s", source_key, digest)


def download_source(
    source_key: str,
    raw_root: Path,
    *,
    sources_path: Path = DEFAULT_SOURCES_FILE,
    extract: bool = True,
    dry_run: bool = False,
) -> Path | None:
    """Download, verify SHA-256, record provenance, and optionally extract a registered source."""
    registry = load_sources(sources_path)
    sources = registry.get("sources", {})
    if source_key not in sources:
        raise KeyError(f"Unknown source '{source_key}'. Known: {sorted(sources)}")

    entry = sources[source_key]
    url, dataset = str(entry["url"]), str(entry["dataset"])
    filename = Path(url.split("?", maxsplit=1)[0]).name or f"{source_key}.zip"
    target = raw_root / dataset / filename

    if dry_run:
        logger.info("[DRY-RUN] Would download %s -> %s (license=%s)", url, target, entry["license"])
        return None
    if not target.exists():
        logger.info("Downloading %s -> %s ...", url, target)
        download_file(url, target)

    _verify_or_record_sha256(registry, entry, source_key, target, sources_path)
    if extract and target.suffix.lower() == ".zip":
        extract_dir = raw_root / dataset
        logger.info("Extracting %s -> %s ...", target, extract_dir)
        with zipfile.ZipFile(target, "r") as zf:
            zf.extractall(extract_dir)
    return target


def main() -> None:
    """CLI entrypoint for downloading datasets."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Download licensed road damage datasets.")
    parser.add_argument(
        "--dataset", choices=["rdd2022_mvp", "rdd2022_all", "br_dnit"], required=True
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES_FILE)
    parser.add_argument("--no-extract", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    keys_by_dataset = {
        "rdd2022_mvp": [
            "rdd2022_japan",
            "rdd2022_india",
            "rdd2022_czech",
            "rdd2022_united_states",
            "rdd2022_china_motorbike",
        ],
        "rdd2022_all": [
            "rdd2022_japan",
            "rdd2022_india",
            "rdd2022_czech",
            "rdd2022_united_states",
            "rdd2022_china_motorbike",
            "rdd2022_norway",
        ],
        "br_dnit": ["br_dnit"],
    }
    for key in keys_by_dataset[args.dataset]:
        download_source(
            key,
            args.raw_dir,
            sources_path=args.sources,
            extract=not args.no_extract,
            dry_run=args.dry_run,
        )


if __name__ == "__main__":
    main()
