"""PCB entities: BoardOutline, Track, Via, CopperArea, PlacedComponent, PCB."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .base import ID, TimestampedModel, new_id
from .enums import Layer


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float
    y: float


class BoardOutline(TimestampedModel):
    """The board contour. Coordinates in mm (EasyEDA Pro PCB unit)."""

    id: ID = Field(default_factory=new_id)
    pcb_id: ID
    shape: str = "polygon"          # polygon / rect / circle
    points: list[Point] = Field(default_factory=list)
    thickness: float = 0.0

    @model_validator(mode="after")
    def _check_points(self) -> "BoardOutline":
        if self.shape == "polygon" and len(self.points) < 3:
            raise ValueError("polygon board outline requires >= 3 points")
        return self


class Track(TimestampedModel):
    """A copper trace segment."""

    id: ID = Field(default_factory=new_id)
    pcb_id: ID
    net: str = ""                  # net name (empty = unconnected)
    layer: Layer = Layer.TOP
    x1: float
    y1: float
    x2: float
    y2: float
    width: float = 0.254          # mm; 10 mil default
    locked: bool = False

    @field_validator("width")
    @classmethod
    def _width_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("track width must be > 0")
        return v


class Via(TimestampedModel):
    """A plated through-hole via between two layers."""

    id: ID = Field(default_factory=new_id)
    pcb_id: ID
    net: str = ""
    x: float
    y: float
    drill: float = 0.3            # mm
    size: float = 0.6             # mm (annular ring diameter)
    start_layer: Layer = Layer.TOP
    end_layer: Layer = Layer.BOTTOM
    locked: bool = False

    @field_validator("drill", "size")
    @classmethod
    def _positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("via drill/size must be > 0")
        return v


class CopperArea(TimestampedModel):
    """A copper pour region on a layer, tied to a net."""

    id: ID = Field(default_factory=new_id)
    pcb_id: ID
    net: str = ""
    layer: Layer = Layer.TOP
    points: list[Point] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_points(self) -> "CopperArea":
        if len(self.points) < 3:
            raise ValueError("copper area requires >= 3 points")
        return self


class PlacedComponent(TimestampedModel):
    """A component placed on the PCB (references the schematic component)."""

    id: ID = Field(default_factory=new_id)
    pcb_id: ID
    component_id: ID              # references Component.id in the schematic
    designator: str
    x: float = 0.0               # mm
    y: float = 0.0
    rotation: float = 0.0
    layer: Layer = Layer.TOP
    footprint_name: str = ""


class PCB(TimestampedModel):
    """A PCB document with its physical objects."""

    id: ID = Field(default_factory=new_id)
    project_id: ID
    name: str = "PCB1"
    layer_count: int = 2
    board_outline: Optional[BoardOutline] = None
    components: list[PlacedComponent] = Field(default_factory=list)
    tracks: list[Track] = Field(default_factory=list)
    vias: list[Via] = Field(default_factory=list)
    copper_areas: list[CopperArea] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_ownership(self) -> "PCB":
        for t in self.tracks:
            if t.pcb_id != self.id:
                raise ValueError("track pcb_id mismatch")
        for v in self.vias:
            if v.pcb_id != self.id:
                raise ValueError("via pcb_id mismatch")
        if self.board_outline and self.board_outline.pcb_id != self.id:
            raise ValueError("board_outline pcb_id mismatch")
        return self
