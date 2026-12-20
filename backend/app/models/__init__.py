"""Unified engineering data model for CostPilot AI.

All entities are Pydantic v2 models so they serialize cleanly to JSON (the
on-disk project format) and validate input at the API boundary.

Entity graph:
    Project 1─* Schematic 1─* Component 1─* Pin
    Project 1─* Schematic 1─* Net (Pin refs)
    Project 1─* PCB 1─* {BoardOutline, Track, Via, CopperArea, PlacedComponent}
    Project 1─1 BOM 1─* BOMItem
    Project 1─* DesignConstraint
    Project 1─* EngineeringChange
    Project 1─* ValidationResult

Identification: every entity carries a unique string id (uuid4 hex). Cross-entity
references use these ids (e.g. Component.schematic_id, Pin.net_id).
"""

from .base import ID, TimestampedModel, new_id
from .enums import (
    CheckType,
    ChangeStatus,
    ChangeType,
    ConstraintType,
    Layer,
    NetClass,
    ValidationStatus,
)
from .schematic import Component, Net, Pin, Schematic, Sheet
from .footprint import Footprint, Pad
from .pcb import (
    BoardOutline,
    CopperArea,
    PCB,
    PlacedComponent,
    Track,
    Via,
)
from .bom import BOM, BOMItem
from .project import (
    DesignConstraint,
    EngineeringChange,
    Project,
    ValidationResult,
)

__all__ = [
    "ID",
    "TimestampedModel",
    "new_id",
    "Footprint",
    "Pad",
    "CheckType",
    "ChangeStatus",
    "ChangeType",
    "ConstraintType",
    "Layer",
    "NetClass",
    "ValidationStatus",
    "Component",
    "Net",
    "Pin",
    "Schematic",
    "Sheet",
    "Footprint",
    "Pad",
    "BoardOutline",
    "CopperArea",
    "PCB",
    "PlacedComponent",
    "Track",
    "Via",
    "BOM",
    "BOMItem",
    "DesignConstraint",
    "EngineeringChange",
    "Project",
    "ValidationResult",
]
