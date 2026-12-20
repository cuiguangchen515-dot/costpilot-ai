"""器件参数模型：VERIFIED / UNKNOWN / CONFLICTED。

器件参数不套用用户需求模型的 ``value_status``，避免把数据手册参数
伪装成用户提出的 ``EXPLICIT`` 需求。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DeviceParameterState = Literal["VERIFIED", "UNKNOWN", "CONFLICTED"]
DeviceSourceType = Literal["CATALOG", "DATASHEET"]
DeviceUnknownReason = Literal["LIBRARY_MISSING", "DATASHEET_MISSING", "PENDING_SELECTION"]

_VALID_SOURCE_TYPES = {"CATALOG", "DATASHEET"}
_VALID_UNKNOWN_REASONS = {"LIBRARY_MISSING", "DATASHEET_MISSING", "PENDING_SELECTION"}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeviceSource(_Strict):
    source_type: DeviceSourceType
    source_id: str
    datasheet_version: str | None = None
    location: str | None = None

    @model_validator(mode="after")
    def _source_complete(self) -> "DeviceSource":
        if not self.source_id.strip():
            raise ValueError("device source_id must not be empty")
        return self


class DeviceParameter(_Strict):
    parameter: str
    value: float | str | bool | dict[str, float] | None = None
    unit: str | None = None
    state: DeviceParameterState
    source_type: DeviceSourceType | None = None
    source_id: str | None = None
    datasheet_version: str | None = None
    location: str | None = None
    verification: str | None = None
    unknown_reason: DeviceUnknownReason | None = None
    conflicts: list[DeviceSource] = Field(default_factory=list)

    @model_validator(mode="after")
    def _state_rules(self) -> "DeviceParameter":
        if not self.parameter.strip():
            raise ValueError("parameter must not be empty")
        if self.state == "VERIFIED":
            if self.source_type not in _VALID_SOURCE_TYPES:
                raise ValueError("VERIFIED requires source_type CATALOG or DATASHEET")
            for field in ("source_id", "datasheet_version", "location", "verification"):
                if not getattr(self, field):
                    raise ValueError(f"VERIFIED requires {field}")
            if self.unknown_reason is not None:
                raise ValueError("VERIFIED must not carry unknown_reason")
            if self.conflicts:
                raise ValueError("VERIFIED must not carry conflicts")
        elif self.state == "UNKNOWN":
            if self.unknown_reason not in _VALID_UNKNOWN_REASONS:
                raise ValueError(
                    "UNKNOWN requires unknown_reason LIBRARY_MISSING/DATASHEET_MISSING/PENDING_SELECTION"
                )
            if self.value is not None:
                raise ValueError("UNKNOWN must not claim a value")
            if self.conflicts:
                raise ValueError("UNKNOWN must not carry conflicts")
        elif self.state == "CONFLICTED":
            if len(self.conflicts) < 2:
                raise ValueError("CONFLICTED requires at least two conflicting sources")
            if self.unknown_reason is not None:
                raise ValueError("CONFLICTED must not carry unknown_reason")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class DeviceParameterModel(_Strict):
    device_ref: str
    parameters: list[DeviceParameter] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> "DeviceParameterModel":
        names = [item.parameter for item in self.parameters]
        if len(names) != len(set(names)):
            raise ValueError("duplicate device parameter")
        if not self.device_ref.strip():
            raise ValueError("device_ref must not be empty")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


__all__ = [
    "DeviceParameter",
    "DeviceParameterModel",
    "DeviceParameterState",
    "DeviceSource",
]
