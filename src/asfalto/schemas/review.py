"""Human-in-the-loop review queue and decision schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .primitives import BBox, DefectClass, Strict


class ReviewItem(Strict):
    """Single pending observation presented in the HITL review queue."""

    observation_id: str
    defect_id: str | None
    frame_id: str
    image_url: str
    cls: DefectClass
    score: float
    bbox: BBox
    captured_at: datetime | None
    lat: float | None
    lon: float | None


class ReviewDecision(Strict):
    """Reviewer decision on a single observation."""

    action: Literal["accept", "reject", "relabel"]
    new_cls: DefectClass | None = None
    reviewer: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _relabel_needs_cls(self) -> ReviewDecision:
        if (self.action == "relabel") != (self.new_cls is not None):
            raise ValueError("new_cls is required if and only if action='relabel'")
        return self
