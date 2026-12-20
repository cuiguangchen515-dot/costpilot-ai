"""Enumerations used across the engineering data model."""
from __future__ import annotations

from enum import Enum


class Layer(str, Enum):
    """PCB layers. Values are stable identifiers used by the EDA adapter."""

    TOP = "1"          # Top copper / component layer
    BOTTOM = "2"       # Bottom copper
    INNER1 = "3"
    INNER2 = "4"
    TOP_SILK = "5"
    BOTTOM_SILK = "6"
    TOP_MASK = "7"
    BOTTOM_MASK = "8"
    BOARD_OUTLINE = "11"
    TOP_PASTE = "9"
    BOTTOM_PASTE = "10"
    DOCUMENT = "12"


class NetClass(str, Enum):
    POWER = "power"
    GROUND = "ground"
    SIGNAL = "signal"
    ANALOG = "analog"
    HIGH_SPEED = "high_speed"


class CheckType(str, Enum):
    ERC = "erc"
    DRC = "drc"
    SIMULATION = "simulation"
    BOM_CONSISTENCY = "bom_consistency"
    FOOTPRINT = "footprint"
    DFM = "dfm"


class ValidationStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"
    SKIPPED = "skipped"


class ConstraintType(str, Enum):
    ELECTRICAL = "electrical"
    MANUFACTURING = "manufacturing"
    COST = "cost"
    RELIABILITY = "reliability"
    GEOMETRY = "geometry"


class ChangeType(str, Enum):
    CREATE = "create"
    MODIFY = "modify"
    DELETE = "delete"
    REPLACE = "replace"
    OPTIMIZE = "optimize"


class ChangeStatus(str, Enum):
    PROPOSED = "proposed"
    APPLIED = "applied"
    VERIFIED = "verified"
    REVERTED = "reverted"
    REJECTED = "rejected"
