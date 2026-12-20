"""Schematic entities: Sheet, Pin, Net, Component, Schematic."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .base import ID, TimestampedModel, new_id
from .enums import NetClass


class Sheet(BaseModel):
    """Drawing sheet definition (size / title block)."""

    model_config = ConfigDict(extra="forbid")

    size: str = "A4"
    width: float = 1170.0   # units of 0.01 inch (matches EasyEDA Pro)
    height: float = 825.0
    title: str = ""
    show_title_block: bool = True


class Pin(TimestampedModel):
    """A single pin of a schematic component, optionally bound to a net."""

    id: ID = Field(default_factory=new_id)
    component_id: ID
    pin_number: str                          # e.g. "1", "2", "A0"
    name: str = ""                           # e.g. "VCC", "GND", "TRIG"
    net_id: Optional[ID] = None              # null = unconnected
    x: float = 0.0
    y: float = 0.0

    @field_validator("pin_number")
    @classmethod
    def _pin_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("pin_number must not be empty")
        return v


class Net(TimestampedModel):
    """A named electrical net; collects the pin ids connected to it."""

    id: ID = Field(default_factory=new_id)
    schematic_id: ID
    name: str
    net_class: NetClass = NetClass.SIGNAL
    pin_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("net name must not be empty")
        return v


class Component(TimestampedModel):
    """A placed schematic component instance."""

    id: ID = Field(default_factory=new_id)
    schematic_id: ID
    designator: str                          # e.g. "R1", "U1" — unique in schematic
    comment: str = ""                        # e.g. "NE555", "10kΩ"
    value: str = ""
    footprint_id: Optional[ID] = None
    manufacturer_part: str = ""              # e.g. "0603WAF1002T5E"
    manufacturer: str = ""
    supplier: str = "LCSC"
    supplier_part: str = ""                  # LCSC number, e.g. "C25804"
    library_uuid: str = ""                   # EasyEDA library device uuid
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    attributes: dict[str, str] = Field(default_factory=dict)

    @field_validator("designator")
    @classmethod
    def _designator_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("designator must not be empty")
        return v


class Schematic(TimestampedModel):
    """One schematic page (sheet) with its components and nets."""

    id: ID = Field(default_factory=new_id)
    project_id: ID
    name: str = "Schematic1"
    page_index: int = 0
    sheet: Sheet = Field(default_factory=Sheet)
    components: list[Component] = Field(default_factory=list)
    nets: list[Net] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_uniqueness(self) -> "Schematic":
        # Designators must be unique within the schematic.
        seen: set[str] = set()
        for c in self.components:
            if c.designator in seen:
                raise ValueError(f"duplicate designator '{c.designator}' in schematic {self.name}")
            seen.add(c.designator)
        # Net names must be unique within the schematic.
        nseen: set[str] = set()
        for n in self.nets:
            if n.name in nseen:
                raise ValueError(f"duplicate net name '{n.name}' in schematic {self.name}")
            nseen.add(n.name)
        # Components/pins must reference this schematic.
        for c in self.components:
            if c.schematic_id != self.id:
                raise ValueError(f"component {c.designator} schematic_id mismatch")
        for n in self.nets:
            if n.schematic_id != self.id:
                raise ValueError(f"net {n.name} schematic_id mismatch")
        return self

    def component_by_designator(self, designator: str) -> Optional[Component]:
        return next((c for c in self.components if c.designator == designator), None)
