"""M3.1 结构化设计计划的数据契约。

四个根对象：
  Requirement     —— 从自然语言提取的硬件需求（含提取证据）
  ComponentPlan   —— 器件选型结果（绑定真实 EDA 库器件与引脚）
  NetlistPlan     —— 预期网表（唯一电气真值，引脚标识 REFDES.PIN）
  ValidationReport—— 计划级校验判定（不等于真实电气验证）

约定：
  - 所有模型 extra="forbid"，拒绝未知字段；
  - 所有 JSON 均为确定性输出，不含时间戳/随机数，便于字节级比对与回放；
  - 字段使用 snake_case，与 backend/app/models 既有约定一致。
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0"
PIN_REF_RE = r"^[A-Z][A-Z0-9]*[0-9]+\.[A-Za-z0-9]+$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- #
# Requirement
# --------------------------------------------------------------------------- #
class Supply(_Strict):
    voltage_v: float = Field(gt=0)
    tolerance_pct: float = Field(ge=0)
    current_max_ma: float = Field(gt=0)


class FunctionSpec(_Strict):
    id: str
    description: str
    outputs: list[str] = Field(default_factory=list)


class OutputSpec(_Strict):
    name: str
    type: Literal["visual", "analog", "digital"]
    behavior: str
    load_ma: float = Field(ge=0)


class AcceptanceCriteria(_Strict):
    frequency_min_hz: float = Field(gt=0)
    frequency_max_hz: float = Field(gt=0)
    duty_min_pct: float = Field(ge=0, le=100)
    duty_max_pct: float = Field(ge=0, le=100)
    led_current_min_ma: float = Field(ge=0)
    led_current_max_ma: float = Field(ge=0)

    @model_validator(mode="after")
    def _ranges_ordered(self) -> "AcceptanceCriteria":
        if self.frequency_min_hz > self.frequency_max_hz:
            raise ValueError("frequency_min_hz must be <= frequency_max_hz")
        if self.duty_min_pct > self.duty_max_pct:
            raise ValueError("duty_min_pct must be <= duty_max_pct")
        if self.led_current_min_ma > self.led_current_max_ma:
            raise ValueError("led_current_min_ma must be <= led_current_max_ma")
        return self


class DesignConstraints(_Strict):
    real_parts_only: bool
    editable_schematic: bool
    temperature_c: list[float] = Field(min_length=2, max_length=2)
    acceptance: AcceptanceCriteria


class ExtractionEvidence(_Strict):
    field: str
    value: str
    rule: str
    matched_text: str


class Requirement(_Strict):
    schema_version: str = SCHEMA_VERSION
    title: str
    summary: str
    circuit_type: Literal["ne555_astable"]
    supply: Supply
    functions: list[FunctionSpec] = Field(min_length=1)
    outputs: list[OutputSpec] = Field(min_length=1)
    constraints: DesignConstraints
    assumptions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    status: Literal["OK", "NEEDS_REVIEW"]
    extraction: list[ExtractionEvidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def _status_matches_questions(self) -> "Requirement":
        expected = "NEEDS_REVIEW" if self.open_questions else "OK"
        if self.status != expected:
            raise ValueError(f"status must be {expected} when open_questions={len(self.open_questions)}")
        return self


# --------------------------------------------------------------------------- #
# ComponentSpec / ComponentPlan
# --------------------------------------------------------------------------- #
class PinSpec(_Strict):
    number: str
    name: str
    function_role: str
    pad_number: str
    side: str
    evidence: str

    @field_validator("number", "pad_number")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("pin/pad number must not be empty")
        return v


class LibraryRef(_Strict):
    library_uuid: str
    device_uuid: str
    symbol_uuid: str
    symbol_name: str
    footprint_uuid: str
    footprint_name: str
    source: str


class PinPadMapping(_Strict):
    symbol_pin_count: int = Field(ge=1)
    footprint_pad_count: int = Field(ge=1)
    symbol_pin_numbers: list[str]
    footprint_pad_numbers: list[str]
    numbers_equal: bool
    missing_in_footprint: list[str] = Field(default_factory=list)
    extra_in_footprint: list[str] = Field(default_factory=list)


class ElectricalParams(_Strict):
    value: str = ""
    tolerance: str = ""
    power: str = ""
    voltage_rating: str = ""
    extra: dict[str, str] = Field(default_factory=dict)


class ComponentSpec(_Strict):
    refdes: str
    role: Literal["timer", "resistor", "capacitor", "led"]
    part_number: str
    manufacturer: str
    supplier: str
    supplier_part: str
    package: str
    library: LibraryRef
    pins: list[PinSpec] = Field(min_length=1)
    mapping: PinPadMapping
    parameters: ElectricalParams
    selection_rationale: str
    evidence: list[str] = Field(min_length=1)
    alternates: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _pins_match_mapping(self) -> "ComponentSpec":
        numbers = [p.number for p in self.pins]
        if len(numbers) != len(set(numbers)):
            raise ValueError(f"{self.refdes}: duplicate pin numbers")
        if len(self.pins) != self.mapping.symbol_pin_count:
            raise ValueError(f"{self.refdes}: pin count != symbol_pin_count")
        if not self.mapping.numbers_equal:
            raise ValueError(f"{self.refdes}: symbol pins and footprint pads do not match")
        missing = [n for n in numbers if n not in self.mapping.symbol_pin_numbers]
        if missing:
            raise ValueError(f"{self.refdes}: pins not in symbol: {missing}")
        for p in self.pins:
            if p.pad_number not in self.mapping.footprint_pad_numbers:
                raise ValueError(f"{self.refdes}: pad {p.pad_number} not in footprint")
        if not self.selection_rationale.strip():
            raise ValueError(f"{self.refdes}: empty selection_rationale")
        return self


class SelectionAnalysis(_Strict):
    target_frequency_hz: float
    computed_frequency_hz: float
    computed_duty_pct: float
    t_high_s: float
    t_low_s: float
    r1_ohm: float
    r2_ideal_ohm: float
    r2_selected_ohm: float
    c1_farad: float
    r3_max_ohm: float
    r3_selected_ohm: float
    led_current_min_ma: float
    led_current_max_ma: float
    assumptions: list[str] = Field(default_factory=list)


class SelectionCheck(_Strict):
    check_id: str
    status: Literal["PASS", "FAIL"]
    detail: str


class ComponentPlan(_Strict):
    schema_version: str = SCHEMA_VERSION
    components: list[ComponentSpec] = Field(min_length=1)
    analysis: SelectionAnalysis
    checks: list[SelectionCheck] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_refdes(self) -> "ComponentPlan":
        seen = set()
        for c in self.components:
            if c.refdes in seen:
                raise ValueError(f"duplicate refdes {c.refdes}")
            seen.add(c.refdes)
        return self


# --------------------------------------------------------------------------- #
# NetlistPlan
# --------------------------------------------------------------------------- #
class PinRef(_Strict):
    pin: str
    role: str

    @field_validator("pin")
    @classmethod
    def _pin_format(cls, v: str) -> str:
        if not re.match(PIN_REF_RE, v):
            raise ValueError(f"invalid pin reference: {v}")
        return v


class NetSpec(_Strict):
    name: str
    net_class: Literal["power", "ground", "signal"]
    pins: list[PinRef] = Field(min_length=1)
    rationale: str
    evidence: str

    @field_validator("name")
    @classmethod
    def _name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("net name must not be empty")
        return v


class NetlistSummary(_Strict):
    component_count: int = Field(ge=1)
    net_count: int = Field(ge=1)
    pin_count: int = Field(ge=1)
    no_connect_count: int = Field(ge=0)


class NetRules(_Strict):
    units: Literal["mil"] = "mil"
    wire_width_mil: float = Field(default=10, gt=0)
    min_pin_clearance_mil: float = Field(default=10, gt=0)


class NetlistPlan(_Strict):
    schema_version: str = SCHEMA_VERSION
    design_title: str
    components: list[str] = Field(min_length=1)
    nets: list[NetSpec] = Field(min_length=1)
    no_connect: list[PinRef] = Field(default_factory=list)
    rules: NetRules = Field(default_factory=NetRules)
    summary: NetlistSummary
    expected_netlist_sha256: str

    @model_validator(mode="after")
    def _unique_names_and_membership(self) -> "NetlistPlan":
        names = [n.name for n in self.nets]
        if len(names) != len(set(names)):
            raise ValueError("duplicate net names")
        seen: set[str] = set()
        for n in self.nets:
            for p in n.pins:
                if p.pin in seen:
                    raise ValueError(f"pin {p.pin} belongs to more than one net")
                seen.add(p.pin)
        for p in self.no_connect:
            if p.pin in seen:
                raise ValueError(f"no-connect pin {p.pin} also appears in a net")
            seen.add(p.pin)
        if self.summary.net_count != len(self.nets):
            raise ValueError("summary.net_count mismatch")
        return self


# --------------------------------------------------------------------------- #
# ValidationReport
# --------------------------------------------------------------------------- #
class CheckResult(_Strict):
    check_id: str
    title: str
    status: Literal["PASS", "FAIL", "WARN", "SKIP"]
    detail: str
    evidence: list[str] = Field(default_factory=list)


class ValidationSummary(_Strict):
    checks_total: int
    checks_passed: int
    checks_failed: int
    checks_warned: int
    pins_total: int
    pins_assigned: int
    pins_no_connect: int
    pins_floating: int
    nets_total: int
    nets_singleton: int
    pins_in_multiple_nets: int


class ValidationReport(_Strict):
    schema_version: str = SCHEMA_VERSION
    verdict: Literal["PASS", "FAIL", "NEEDS_REVIEW"]
    scope: Literal["PLAN_ONLY"] = "PLAN_ONLY"
    checks: list[CheckResult] = Field(min_length=1)
    summary: ValidationSummary
    expected_netlist_sha256: str
    plan_sha256: str
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _verdict_consistent(self) -> "ValidationReport":
        has_fail = any(c.status == "FAIL" for c in self.checks)
        if self.verdict == "PASS" and has_fail:
            raise ValueError("verdict PASS but a check failed")
        if self.verdict == "FAIL" and not has_fail:
            raise ValueError("verdict FAIL but no check failed")
        return self


__all__ = [
    "SCHEMA_VERSION",
    "AcceptanceCriteria",
    "CheckResult",
    "ComponentPlan",
    "ComponentSpec",
    "DesignConstraints",
    "ElectricalParams",
    "ExtractionEvidence",
    "FunctionSpec",
    "LibraryRef",
    "NetRules",
    "NetSpec",
    "NetlistPlan",
    "NetlistSummary",
    "OutputSpec",
    "PinPadMapping",
    "PinRef",
    "PinSpec",
    "Requirement",
    "SelectionAnalysis",
    "SelectionCheck",
    "Supply",
    "ValidationReport",
    "ValidationSummary",
]
