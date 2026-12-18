"""Canonical road defect taxonomy and dataset label mapping (PRD Section 3.3)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CLASSES_CONFIG = Path("configs/classes.yaml")


@dataclass(frozen=True)
class ClassEntry:
    """Single canonical defect class definition."""

    id: int
    name: str
    super_class: str
    enabled: bool
    isp_weight: float


class ClassMap:
    """Lookup table for canonical classes, super-classes, and external dataset labels."""

    def __init__(self, raw: dict[str, Any]) -> None:
        self.entries: list[ClassEntry] = [
            ClassEntry(
                id=int(item["id"]),
                name=str(item["name"]),
                super_class=str(item["super_class"]),
                enabled=bool(item.get("enabled", True)),
                isp_weight=float(item.get("isp_weight", 1.0)),
            )
            for item in raw["classes"]
        ]
        self._by_name: dict[str, ClassEntry] = {e.name: e for e in self.entries}
        self._by_id: dict[int, ClassEntry] = {e.id: e for e in self.entries}
        self.super_classes: list[dict[str, Any]] = list(raw.get("super_classes", []))
        self._super_by_name: dict[str, int] = {
            str(s["name"]): int(s["id"]) for s in self.super_classes
        }
        self.mappings: dict[str, dict[str, str]] = {
            ds: {str(k): str(v) for k, v in mapping.items()}
            for ds, mapping in raw.get("mappings", {}).items()
        }

    @property
    def active_entries(self) -> list[ClassEntry]:
        """Return enabled canonical classes ordered by id."""
        return [e for e in sorted(self.entries, key=lambda x: x.id) if e.enabled]

    def by_name(self, name: str) -> ClassEntry:
        """Fetch canonical class entry by name."""
        return self._by_name[name]

    def by_id(self, class_id: int) -> ClassEntry:
        """Fetch canonical class entry by integer id."""
        return self._by_id[class_id]

    def super_class_of(self, canonical_name: str) -> str:
        """Return super-class name for a canonical defect class."""
        return self._by_name[canonical_name].super_class

    def super_class_id(self, super_name: str) -> int:
        """Return integer id for a super-class name."""
        return self._super_by_name[super_name]

    def map_label(
        self, dataset: str, raw_label: str, *, include_disabled: bool = False
    ) -> ClassEntry | None:
        """Map an external dataset label to a canonical ClassEntry, or None if dropped."""
        ds_map = self.mappings.get(dataset, {})
        canonical_name = ds_map.get(raw_label)
        if canonical_name is None:
            return None
        entry = self._by_name.get(canonical_name)
        if entry is None:
            return None
        if not entry.enabled and not include_disabled:
            return None
        return entry

    def coco_categories(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        """Build COCO-format categories list for canonical classes."""
        entries = self.entries if include_disabled else self.active_entries
        return [
            {"id": e.id, "name": e.name, "supercategory": e.super_class}
            for e in sorted(entries, key=lambda x: x.id)
        ]

    def coco_super_categories(self) -> list[dict[str, Any]]:
        """Build COCO-format categories list for super-classes (crack, pothole, ...)."""
        return [
            {"id": int(s["id"]), "name": str(s["name"]), "supercategory": "defect"}
            for s in self.super_classes
            if str(s["name"]) != "patch" or self._by_name["patch"].enabled
        ]


def load_class_map(config_path: Path | str = DEFAULT_CLASSES_CONFIG) -> ClassMap:
    """Load canonical ClassMap from YAML configuration."""
    path = Path(config_path)
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return ClassMap(data)
