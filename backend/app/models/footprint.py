"""Footprint (package) library entities."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .base import ID, TimestampedModel, new_id


class Pad(BaseModel):
    """A footprint pad."""

    model_config = ConfigDict(extra="forbid")

    number: str               # e.g. "1", "2" — must match component pin number
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    shape: str = "rect"      # rect / oval / circle
    net_id: str | None = None


class Footprint(TimestampedModel):
    """A reusable package/footprint definition."""

    id: ID = Field(default_factory=new_id)
    name: str                          # e.g. "0603", "SOP-8_L5.0-W4.0-P1.27-LS6.0-BL"
    description: str = ""
    pads: list[Pad] = Field(default_factory=list)
    outline_points: list[tuple[float, float]] = Field(default_factory=list)
    source: str = ""                  # provenance: "LCSC" / "library" / "custom"
