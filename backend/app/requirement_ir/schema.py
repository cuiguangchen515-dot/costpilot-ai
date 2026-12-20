"""Requirement IR v2 数据契约（M4.1-R2 / R3）。

用户设计需求与器件参数模型分离：
- ``design_requirements`` 只记录用户需求、推导和假设；
- ``derived_device_constraints`` 与 ``DeviceParameterModel`` 记录器件约束；
- ``CATALOG`` / ``DATASHEET`` 不得进入用户需求字段。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .lint import lint_path

SCHEMA_VERSION = "2.0"
RULE_SET_VERSION = "m4.1-r3.1"

ValueStatus = Literal["EXPLICIT", "DERIVED", "ASSUMED", "UNKNOWN", "NOT_APPLICABLE"]
SourceType = Literal["USER_TEXT", "DERIVED", "DEFAULT_WITH_EVIDENCE", "NOT_PROVIDED", "RULE"]
Priority = Literal["classification_required", "planning_required", "optional"]
UnknownReason = Literal["NOT_PROVIDED", "NOT_PARSED", "PENDING_SELECTION"]
NotApplicableReason = Literal[
    "FUNCTION_NOT_APPLICABLE", "TOPOLOGY_NOT_APPLICABLE", "USER_EXCLUDED"
]
Operator = Literal["EQUALS", "RANGE", "LTE", "GTE", "TEXT", "ONE_OF"]

_LEGAL_MATRIX: dict[str, set[str]] = {
    "EXPLICIT": {"USER_TEXT"},
    "DERIVED": {"DERIVED"},
    "ASSUMED": {"DEFAULT_WITH_EVIDENCE"},
    "UNKNOWN": {"NOT_PROVIDED", "RULE"},
    "NOT_APPLICABLE": {"NOT_PROVIDED", "RULE"},
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InputInfo(_Strict):
    text_sha256: str
    code_point_count: int = Field(ge=0)


class Evidence(_Strict):
    evidence_id: str
    path: str
    span: tuple[int, int]
    span_basis: Literal["original_unicode_codepoint_half_open"] = (
        "original_unicode_codepoint_half_open"
    )
    utf8_byte_span: tuple[int, int] | None = None
    matched_text: str
    rule_id: str

    @model_validator(mode="after")
    def _span_ordered(self) -> "Evidence":
        start, end = self.span
        if start < 0 or end < start:
            raise ValueError(f"invalid span [{start},{end})")
        if self.utf8_byte_span is not None:
            b0, b1 = self.utf8_byte_span
            if b0 < 0 or b1 < b0:
                raise ValueError(f"invalid utf8_byte_span [{b0},{b1})")
        if not self.evidence_id or not self.rule_id:
            raise ValueError("evidence_id and rule_id must not be empty")
        return self


class FieldValue(_Strict):
    path: str
    value: Any = None
    unit: str | None = None
    operator: Operator = "EQUALS"
    value_status: ValueStatus
    source_type: SourceType
    priority: Priority = "planning_required"
    evidence_ids: list[str] = Field(default_factory=list)
    derivation_rule_id: str | None = None
    derivation_input_evidence_ids: list[str] = Field(default_factory=list)
    assumption_id: str | None = None
    assumption_basis: str | None = None
    unknown_reason: UnknownReason | None = None
    not_applicable_reason: NotApplicableReason | None = None

    @model_validator(mode="after")
    def _legal(self) -> "FieldValue":
        allowed = _LEGAL_MATRIX[self.value_status]
        if self.source_type not in allowed:
            raise ValueError(
                f"{self.value_status} does not allow source_type {self.source_type}; allowed={sorted(allowed)}"
            )
        if self.operator == "RANGE":
            if not isinstance(self.value, dict) or set(self.value) != {"min", "max"}:
                raise ValueError("RANGE requires value={min,max}")
            if self.value["min"] > self.value["max"]:
                raise ValueError("RANGE requires min <= max")
        elif isinstance(self.value, dict):
            raise ValueError("non-RANGE operator must use a scalar value")
        if self.value_status == "EXPLICIT":
            if not self.evidence_ids:
                raise ValueError("EXPLICIT requires evidence_ids")
        elif self.value_status == "DERIVED":
            if not self.derivation_rule_id:
                raise ValueError("DERIVED requires derivation_rule_id")
            if not self.derivation_input_evidence_ids and not self.evidence_ids:
                raise ValueError("DERIVED requires input evidence")
        elif self.value_status == "ASSUMED":
            if not self.assumption_id or not self.assumption_basis:
                raise ValueError("ASSUMED requires assumption_id and assumption_basis")
        elif self.value_status == "UNKNOWN":
            if self.unknown_reason is None:
                raise ValueError("UNKNOWN requires unknown_reason")
        elif self.value_status == "NOT_APPLICABLE":
            if self.not_applicable_reason is None:
                raise ValueError("NOT_APPLICABLE requires not_applicable_reason")
        if self.unknown_reason is not None and self.value_status != "UNKNOWN":
            raise ValueError("unknown_reason only exists when value_status=UNKNOWN")
        if self.not_applicable_reason is not None and self.value_status != "NOT_APPLICABLE":
            raise ValueError("not_applicable_reason only exists when value_status=NOT_APPLICABLE")
        if self.unknown_reason is not None and self.not_applicable_reason is not None:
            raise ValueError("unknown_reason and not_applicable_reason are mutually exclusive")
        return self


class Assumption(_Strict):
    assumption_id: str
    path: str
    basis: str
    value: Any = None


class Derivation(_Strict):
    derivation_rule_id: str
    path: str
    input_evidence_ids: list[str] = Field(default_factory=list)
    note: str = ""


class MissingItem(_Strict):
    path: str
    level: Literal["classification_required", "planning_required", "topology_choice"]
    reason: Literal["NOT_PROVIDED", "NOT_PARSED", "NEEDS_CONFIRMATION"] = "NOT_PROVIDED"


class Candidate(_Strict):
    family: str
    supported: bool
    rationale: str


class TopologyInfo(_Strict):
    family: str | None
    classification_status: Literal["OK", "NEEDS_INPUT", "UNSUPPORTED"]
    candidates: list[Candidate] = Field(default_factory=list)
    device_hint: str | None = None
    implementation_hint: str | None = None
    topology_confirmation_required: bool = False


class Intent(_Strict):
    function: str
    terms: list[str] = Field(default_factory=list)
    description: str = ""


class Statuses(_Strict):
    classification_status: Literal["OK", "NEEDS_INPUT", "UNSUPPORTED"]
    parameter_status: Literal["OK", "NEEDS_INPUT", "NOT_CHECKED", "UNSUPPORTED"]
    overall_status: Literal["OK", "NEEDS_INPUT", "UNSUPPORTED"]
    selection_status: Literal["NOT_STARTED"] = "NOT_STARTED"


class UnsupportedInfo(_Strict):
    reason: str
    detected_terms: list[str] = Field(default_factory=list)
    candidate_family: str | None = None


class RequirementIR(_Strict):
    schema_version: str = SCHEMA_VERSION
    rule_set_version: str = RULE_SET_VERSION
    input: InputInfo
    intent: Intent
    topology: TopologyInfo
    design_requirements: dict[str, FieldValue] = Field(default_factory=dict)
    derived_device_constraints: dict[str, Any] = Field(default_factory=dict)
    missing: list[MissingItem] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    derivations: list[Derivation] = Field(default_factory=list)
    status: Statuses
    unsupported: UnsupportedInfo | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "RequirementIR":
        for path in self.design_requirements:
            lint_path(path)
        for item in self.missing:
            lint_path(item.path, allow_meta=True)
        for item in self.evidence:
            lint_path(item.path)
        for item in self.assumptions:
            lint_path(item.path)
        for item in self.derivations:
            lint_path(item.path)
        for key, field in self.design_requirements.items():
            if key != field.path:
                raise ValueError(f"design_requirements key {key} != field.path {field.path}")
        if self.status.classification_status != self.topology.classification_status:
            raise ValueError("classification_status mismatch")
        if self.status.overall_status == "UNSUPPORTED":
            if self.status.classification_status != "UNSUPPORTED":
                raise ValueError("overall UNSUPPORTED requires classification UNSUPPORTED")
            if self.design_requirements:
                raise ValueError("UNSUPPORTED IR must not contain formal design requirements")
        if self.status.classification_status == "NEEDS_INPUT" and self.status.overall_status != "NEEDS_INPUT":
            raise ValueError("classification NEEDS_INPUT requires overall NEEDS_INPUT")
        if self.status.parameter_status == "NEEDS_INPUT" and self.status.overall_status != "NEEDS_INPUT":
            raise ValueError("parameter NEEDS_INPUT requires overall NEEDS_INPUT")
        if self.status.overall_status == "OK":
            if self.status.classification_status != "OK" or self.status.parameter_status != "OK":
                raise ValueError("overall OK requires classification and parameter OK")
            if self.missing:
                raise ValueError("overall OK must not carry missing items")
        if self.topology.family is not None and self.topology.classification_status == "OK":
            if self.topology.family not in {
                "timing.astable_555",
                "analog.buffer_unity",
                "analog.lowpass_rc",
                "power.ldo_linear",
                "led.constant_current",
            }:
                raise ValueError(f"unsupported family {self.topology.family!r} cannot be OK")
        if self.topology.classification_status == "UNSUPPORTED" and self.topology.family is not None:
            if self.topology.family not in {"power.buck_switching", "analog.comparator"}:
                raise ValueError("UNSUPPORTED may only reference registry candidate families")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()


def canonical_json(payload: Any) -> str:
    """确定性序列化：键排序、紧凑分隔、无时间戳/路径。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


__all__ = [
    "Assumption",
    "Candidate",
    "Derivation",
    "Evidence",
    "FieldValue",
    "InputInfo",
    "Intent",
    "MissingItem",
    "NotApplicableReason",
    "RULE_SET_VERSION",
    "RequirementIR",
    "SCHEMA_VERSION",
    "Statuses",
    "TopologyInfo",
    "UnsupportedInfo",
    "UnknownReason",
    "canonical_json",
]
