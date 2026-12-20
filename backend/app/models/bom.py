"""BOM (bill of materials) entities."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .base import ID, TimestampedModel, new_id


class BOMItem(BaseModel):
    """One line of a BOM. A line may aggregate multiple designators (qty > 1)."""

    model_config = ConfigDict(extra="forbid")

    line_no: int
    quantity: int = Field(ge=1)
    comment: str = ""
    designators: list[str] = Field(default_factory=list)   # e.g. ["R1","R2"]
    footprint: str = ""
    value: str = ""
    manufacturer_part: str = ""
    manufacturer: str = ""
    supplier: str = "LCSC"
    supplier_part: str = ""              # LCSC number
    unit_price: Optional[float] = None   # USD; null when price not fetched
    stock: Optional[int] = None          # null when stock not fetched
    price_source: str = ""               # provenance URL / endpoint for traceability

    @property
    def line_total(self) -> Optional[float]:
        if self.unit_price is None:
            return None
        return round(self.unit_price * self.quantity, 6)


class BOM(TimestampedModel):
    id: ID = Field(default_factory=new_id)
    project_id: ID
    items: list[BOMItem] = Field(default_factory=list)
    generated_at_str: str = ""

    @property
    def total_cost(self) -> Optional[float]:
        totals = [i.line_total for i in self.items if i.line_total is not None]
        if not totals:
            return None
        return round(sum(totals), 6)
