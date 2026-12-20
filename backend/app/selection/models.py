"""M4.3.2 器件选型数据契约（引擎版本 m4.3.2-r1）。

- 器件记录必须携带制造商、型号、LCSC 状态、封装、引脚、额定值、温度、
  数据来源与数据版本；
- 参数值区分 ``min/max`` 与来源，缺数据保持 ``UNKNOWN``；
- 匹配状态严格区分直接替换 / 需改外围 / 仅参考 / 数据不足 / 数据冲突；
- 报告使用规范化 JSON + SHA256，保证确定性。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
SELECTION_ENGINE_VERSION = "m4.3.2-r1"

ComponentKind = Literal[
    "timer",
    "opamp",
    "comparator",
    "ldo",
    "buck_ic",
    "mosfet_n",
    "diode",
    "resistor",
    "capacitor",
    "inductor",
    "led",
]
MatchStatus = Literal[
    "DIRECT_REPLACEMENT",
    "DESIGN_CHANGE_REQUIRED",
    "REFERENCE_ONLY",
    "UNKNOWN",
    "CONFLICTED",
]
ReportStatus = Literal["PASS", "DESIGN_CHANGE_REQUIRED", "NEEDS_INPUT", "UNKNOWN", "CONFLICTED"]
TrustState = Literal["VERIFIED", "REFERENCE_ONLY", "UNVERIFIED", "CONFLICTED"]
LcscStatus = Literal["VERIFIED", "UNVERIFIED", "UNKNOWN"]
CheckStatus = Literal["PASS", "FAIL", "UNKNOWN"]
Severity = Literal["HARD", "SOFT"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParamDatum(_Strict):
    """器件参数值：数值 + 单位 + 来源 + 数据版本 + 可信状态。"""

    value: float | str | None = None
    unit: str = ""
    min: float | None = None
    max: float | None = None
    source_ref: str
    data_version: str
    trust: TrustState = "REFERENCE_ONLY"

    @model_validator(mode="after")
    def _consistent(self) -> "ParamDatum":
        if self.value is None and self.min is None and self.max is None:
            raise ValueError("ParamDatum requires value or min/max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("ParamDatum min > max")
        if not self.source_ref.strip() or not self.data_version.strip():
            raise ValueError("ParamDatum requires source_ref and data_version")
        return self


class TemperatureRange(_Strict):
    min_c: float
    max_c: float

    @model_validator(mode="after")
    def _ordered(self) -> "TemperatureRange":
        if self.min_c > self.max_c:
            raise ValueError("temperature min > max")
        return self


class ComponentRecord(_Strict):
    record_id: str
    kind: ComponentKind
    manufacturer: str
    mpn: str
    lcsc: str | None = None
    lcsc_status: LcscStatus = "UNVERIFIED"
    package: str
    pin_count: int = Field(ge=1)
    pins: dict[str, str] = Field(min_length=1)
    ratings: dict[str, ParamDatum] = Field(default_factory=dict)
    electrical: dict[str, ParamDatum] = Field(default_factory=dict)
    operating_temp_c: TemperatureRange
    peripheral: dict[str, bool] = Field(default_factory=dict)
    datasheet_ref: str
    data_version: str
    trust_state: TrustState = "REFERENCE_ONLY"
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "ComponentRecord":
        if self.pin_count != len(self.pins):
            raise ValueError(f"{self.record_id}: pin_count != len(pins)")
        if self.lcsc_status == "VERIFIED" and not self.lcsc:
            raise ValueError(f"{self.record_id}: VERIFIED LCSC requires a number")
        if self.trust_state == "VERIFIED" and self.lcsc_status != "VERIFIED":
            raise ValueError(f"{self.record_id}: VERIFIED record requires verified LCSC")
        if not self.datasheet_ref.strip() or not self.data_version.strip():
            raise ValueError(f"{self.record_id}: datasheet_ref and data_version are required")
        return self


class Limit(_Strict):
    min: float | None = None
    max: float | None = None
    unit: str = ""
    required: bool = True

    @model_validator(mode="after")
    def _ordered(self) -> "Limit":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Limit min > max")
        return self


class PinRequirement(_Strict):
    pin: str
    name: str


class ComponentRequirement(_Strict):
    requirement_id: str
    role: ComponentKind
    quantity: int = Field(default=1, ge=1)
    limits: dict[str, Limit] = Field(default_factory=dict)
    preferred_packages: list[str] = Field(default_factory=list)
    required_pins: list[PinRequirement] = Field(default_factory=list)
    required_flags: dict[str, bool] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _names(self) -> "ComponentRequirement":
        if not self.requirement_id.strip():
            raise ValueError("requirement_id must not be empty")
        keys = [p.pin for p in self.required_pins]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate required pins")
        return self


class SelectionCheck(_Strict):
    check_id: str
    status: CheckStatus
    severity: Severity = "HARD"
    detail: str
    actual: float | str | None = None
    limit: float | str | None = None


class CandidateSelection(_Strict):
    record_id: str
    mpn: str
    manufacturer: str
    lcsc: str | None
    lcsc_status: LcscStatus
    package: str
    data_trust: TrustState
    status: MatchStatus
    checks: list[SelectionCheck] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "CandidateSelection":
        if self.status in ("UNKNOWN", "CONFLICTED", "DESIGN_CHANGE_REQUIRED") and not self.reasons:
            raise ValueError(f"{self.record_id}: {self.status} requires reasons")
        return self


class RejectedRecord(_Strict):
    record_id: str
    mpn: str
    reasons: list[str] = Field(min_length=1)


class SelectionReport(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = SELECTION_ENGINE_VERSION
    requirement: ComponentRequirement
    status: ReportStatus
    candidates: list[CandidateSelection] = Field(default_factory=list)
    rejected: list[RejectedRecord] = Field(default_factory=list)
    selected_record_id: str | None = None
    unknowns: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    report_sha256: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "SelectionReport":
        ids = [c.record_id for c in self.candidates]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate candidate record ids")
        if self.selected_record_id is not None and self.selected_record_id not in ids:
            raise ValueError("selected_record_id not in candidates")
        if self.status == "PASS" and self.selected_record_id is None:
            raise ValueError("PASS requires a selected record")
        if self.status == "DESIGN_CHANGE_REQUIRED":
            if self.selected_record_id is None:
                raise ValueError("DESIGN_CHANGE_REQUIRED requires a selected record")
        if self.status == "CONFLICTED" and not any(
            c.status == "CONFLICTED" for c in self.candidates
        ):
            raise ValueError("CONFLICTED report requires a conflicted candidate")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def compute_sha256(self) -> str:
        payload = self.to_dict()
        payload["report_sha256"] = ""
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()

    def finalized(self) -> "SelectionReport":
        return self.model_copy(update={"report_sha256": self.compute_sha256()})


class SelectionBundle(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = SELECTION_ENGINE_VERSION
    generated_by: str = "scripts/m4_3_2/run_selection.py"
    reports: list[SelectionReport] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


__all__ = [
    "CandidateSelection",
    "CheckStatus",
    "ComponentKind",
    "ComponentRecord",
    "ComponentRequirement",
    "LcscStatus",
    "Limit",
    "MatchStatus",
    "ParamDatum",
    "PinRequirement",
    "RejectedRecord",
    "ReportStatus",
    "SELECTION_ENGINE_VERSION",
    "SCHEMA_VERSION",
    "SelectionBundle",
    "SelectionCheck",
    "SelectionReport",
    "TemperatureRange",
    "TrustState",
    "canonical_json",
]
