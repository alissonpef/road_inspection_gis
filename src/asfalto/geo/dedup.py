"""Intra-inspection spatio-temporal deduplication of defect observations."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from asfalto.geo.utm import to_utm_transformer

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
RANK_SEVERITY = {0: "low", 1: "medium", 2: "high"}


@dataclass(frozen=True)
class ObsPoint:
    """Georeferenced defect observation candidate for clustering."""

    lat: float
    lon: float
    super_cls: str
    cls: str
    score: float
    severity: str
    captured_at: datetime | None = None
    seq: int = 0
    obs_id: str | None = None


@dataclass(frozen=True)
class ClusterSummary:
    """Aggregated defect geometry and attributes derived from a cluster of observations."""

    indices: list[int]
    lat: float
    lon: float
    cls: str
    super_cls: str
    max_severity: str
    max_score: float
    first_seen_at: datetime | None
    last_seen_at: datetime | None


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


def _within_time_or_seq(oi: ObsPoint, oj: ObsPoint, max_dt_s: float, max_dseq: int) -> bool:
    if oi.captured_at is not None and oj.captured_at is not None:
        return abs((oi.captured_at - oj.captured_at).total_seconds()) <= max_dt_s
    return abs(oi.seq - oj.seq) <= max_dseq


def cluster_observations(
    obs: list[ObsPoint],
    *,
    eps_m: float = 5.0,
    max_dt_s: float = 10.0,
    max_dseq: int = 5,
) -> list[list[int]]:
    """Cluster observations of the same super-class within `eps_m` meters and `max_dt_s` seconds."""
    n = len(obs)
    if n == 0:
        return []

    _epsg, fwd = to_utm_transformer(obs[0].lat, obs[0].lon)
    coords = [fwd.transform(o.lon, o.lat) for o in obs]

    uf = _UnionFind(n)
    for i in range(n):
        oi = obs[i]
        xi, yi = coords[i]
        for j in range(i + 1, n):
            oj = obs[j]
            if oi.super_cls != oj.super_cls:
                continue
            if not _within_time_or_seq(oi, oj, max_dt_s, max_dseq):
                continue
            xj, yj = coords[j]
            if math.hypot(xi - xj, yi - yj) <= eps_m:
                uf.union(i, j)

    grouped: dict[int, list[int]] = defaultdict(list)
    for idx in range(n):
        grouped[uf.find(idx)].append(idx)
    return [grouped[k] for k in sorted(grouped)]


def aggregate_cluster(obs: list[ObsPoint], indices: list[int]) -> ClusterSummary:
    """Compute score-weighted centroid, winning class, and max severity for a cluster."""
    members = [obs[i] for i in indices]
    total_w = sum(max(m.score, 1e-6) for m in members)
    lat = sum(m.lat * max(m.score, 1e-6) for m in members) / total_w
    lon = sum(m.lon * max(m.score, 1e-6) for m in members) / total_w

    cls_scores: dict[str, float] = defaultdict(float)
    for member in members:
        cls_scores[member.cls] += member.score
    best_cls = max(sorted(cls_scores), key=lambda c: cls_scores[c])

    max_sev_rank = max(SEVERITY_RANK.get(m.severity, 0) for m in members)
    max_score = max(m.score for m in members)
    timestamps = [m.captured_at for m in members if m.captured_at is not None]
    first_seen = min(timestamps) if timestamps else None
    last_seen = max(timestamps) if timestamps else None

    return ClusterSummary(
        indices=list(indices),
        lat=lat,
        lon=lon,
        cls=best_cls,
        super_cls=members[0].super_cls,
        max_severity=RANK_SEVERITY[max_sev_rank],
        max_score=max_score,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
    )
