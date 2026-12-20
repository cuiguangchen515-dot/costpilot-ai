"""Project-level entities: DesignConstraint, EngineeringChange, ValidationResult, Project."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .base import ID, TimestampedModel, new_id, utcnow
from .bom import BOM
from .enums import ChangeStatus, ChangeType, CheckType, ConstraintType, ValidationStatus
from .pcb import PCB
from .schematic import Schematic


class DesignConstraint(BaseModel):
    """A user or rule-specified constraint that must not be violated.

    Example: {'type':'electrical','scope':'net:5V','key':'max_current','value':'2A'}
    """

    model_config = ConfigDict(extra="forbid")

    id: ID = Field(default_factory=new_id)
    type: ConstraintType
    scope: str = ""                 # what the constraint applies to
    key: str
    value: str
    unit: str = ""
    hard: bool = True              # hard constraints cannot be violated; soft are goals
    description: str = ""


class Issue(BaseModel):
    """A single ERC/DRC/DFM issue."""

    model_config = ConfigDict(extra="forbid")

    severity: str = "error"        # error / warning
    message: str
    location: str = ""             # designator / net / coordinate


class ValidationResult(TimestampedModel):
    id: ID = Field(default_factory=new_id)
    project_id: ID
    check_type: CheckType
    status: ValidationStatus = ValidationStatus.SKIPPED
    errors: list[Issue] = Field(default_factory=list)
    warnings: list[Issue] = Field(default_factory=list)
    executed_at: datetime = Field(default_factory=utcnow)
    details: dict = Field(default_factory=dict)
    summary: str = ""

    @property
    def passed(self) -> bool:
        return self.status == ValidationStatus.PASS


class EngineeringChange(TimestampedModel):
    """A recorded modification to the engineering, for traceability."""

    id: ID = Field(default_factory=new_id)
    project_id: ID
    type: ChangeType
    description: str
    status: ChangeStatus = ChangeStatus.PROPOSED
    author: str = "agent"
    before_snapshot: str = ""      # file/ref of the before state
    after_snapshot: str = ""
    rationale: str = ""            # why the change was made
    verification_ref: Optional[ID] = None


class Project(TimestampedModel):
    """Top-level container for one CostPilot hardware design."""

    id: ID = Field(default_factory=new_id)
    name: str
    description: str = ""
    author: str = ""
    schematics: list[Schematic] = Field(default_factory=list)
    pcbs: list[PCB] = Field(default_factory=list)
    bom: Optional[BOM] = None
    constraints: list[DesignConstraint] = Field(default_factory=list)
    changes: list[EngineeringChange] = Field(default_factory=list)
    validations: list[ValidationResult] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
