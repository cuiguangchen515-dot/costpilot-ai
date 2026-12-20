"""M4.2 Topology IR 数据契约（协议版本 m4.2-r2）。

Topology IR 位于 Requirement IR 与 NetlistPlan 之间：
- 只描述拓扑结构、功能模块、模块连接、I/O 与电源条件、关键参数与来源；
- 不绑定真实器件 UUID / 封装 / 真实引脚编号（那是 M4.4）；
- 不执行 EDA，不选型，不做 M4.3 的方案比较与器件参数核验。

确定性约定：
- 所有模型 ``extra="forbid"``；
- 列表元素按 id 排序由生成器保证，模型校验顺序与唯一性；
- ``canonical()`` 使用键排序 + 紧凑分隔 + 无时间戳/路径；
- 同一输入、同一协议版本必须得到同一 ``sha256``。
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
TOPOLOGY_IR_VERSION = "m4.2-r2"

FamilyCategory = Literal[
    "timing_oscillation",
    "power_conversion",
    "signal_amplification",
    "signal_filtering",
    "comparison_detection",
    "switch_control",
]
Status = Literal["SUPPORTED", "NEEDS_INPUT", "UNSUPPORTED"]
ParamStatus = Literal["EXPLICIT", "DERIVED", "ASSUMED", "UNKNOWN", "NOT_APPLICABLE"]
ParamSource = Literal[
    "USER_TEXT",
    "REQUIREMENT_IR",
    "STRUCTURED_INPUT",
    "DERIVED",
    "DEFAULT_WITH_EVIDENCE",
    "NOT_PROVIDED",
    "RULE",
]
PortDirection = Literal["input", "output", "power", "ground", "bidirectional"]
NetClass = Literal["power", "ground", "signal"]
Severity = Literal["HARD", "SOFT"]
MissingReason = Literal[
    "NOT_PROVIDED",
    "PENDING_SELECTION",
    "NOT_SUPPORTED",
    "UNKNOWN_APPLICABILITY",
]
ModuleRole = Literal[
    "timer_555",
    "resistor",
    "capacitor",
    "led",
    "bjt_npn",
    "opamp",
    "comparator",
    "mosfet_n",
    "inductor",
    "diode",
    "regulator_ic",
    "buck_regulator_ic",
    "load",
]
ConversionStatus = Literal["NETLIST_PLAN_READY", "BINDING_REQUIRED", "BLOCKED"]

PARAM_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+|\[[0-9]+\])+$")
MODULE_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*[0-9]+$")
PORT_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
NET_ID_RE = re.compile(r"^[A-Za-z0-9_]+$")

_LEGAL_SOURCES: dict[str, set[str]] = {
    "EXPLICIT": {"USER_TEXT", "REQUIREMENT_IR", "STRUCTURED_INPUT"},
    "DERIVED": {"DERIVED"},
    "ASSUMED": {"DEFAULT_WITH_EVIDENCE"},
    "UNKNOWN": {"NOT_PROVIDED", "RULE"},
    "NOT_APPLICABLE": {"NOT_PROVIDED", "RULE"},
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParamValue(_Strict):
    """关键参数：值 + 状态 + 来源。缺失不得被静默补成确定值。"""

    name: str
    value: Any = None
    unit: str | None = None
    status: ParamStatus
    source: ParamSource
    rule_id: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    assumption_basis: str | None = None
    note: str = ""

    @model_validator(mode="after")
    def _legal(self) -> "ParamValue":
        if not PARAM_NAME_RE.match(self.name):
            raise ValueError(f"invalid parameter name: {self.name!r}")
        allowed = _LEGAL_SOURCES[self.status]
        if self.source not in allowed:
            raise ValueError(
                f"{self.status} does not allow source {self.source}; allowed={sorted(allowed)}"
            )
        if self.status == "EXPLICIT":
            if not self.evidence_ids:
                raise ValueError("EXPLICIT requires evidence_ids")
        elif self.status == "DERIVED":
            if not self.rule_id:
                raise ValueError("DERIVED requires rule_id")
        elif self.status == "ASSUMED":
            if not self.assumption_basis:
                raise ValueError("ASSUMED requires assumption_basis")
        if self.status in ("UNKNOWN", "NOT_APPLICABLE"):
            if self.value is not None:
                raise ValueError(f"{self.status} must not carry a value")
        elif self.value is None:
            raise ValueError(f"{self.status} requires a value")
        if isinstance(self.value, dict):
            if set(self.value) != {"min", "max"}:
                raise ValueError("dict value must be a {min,max} range")
            if self.value["min"] > self.value["max"]:
                raise ValueError("range requires min <= max")
        return self


class Port(_Strict):
    port_id: str
    direction: PortDirection
    signal_type: str = "electrical"
    required: bool = True

    @model_validator(mode="after")
    def _port_id(self) -> "Port":
        if not PORT_ID_RE.match(self.port_id):
            raise ValueError(f"invalid port id: {self.port_id!r}")
        return self


class Module(_Strict):
    module_id: str
    role: ModuleRole
    ports: list[Port] = Field(min_length=1)
    parameters: dict[str, ParamValue] = Field(default_factory=dict)
    part_hint: str = ""
    note: str = ""

    @model_validator(mode="after")
    def _unique_ports(self) -> "Module":
        if not MODULE_ID_RE.match(self.module_id):
            raise ValueError(f"invalid module id: {self.module_id!r}")
        ids = [p.port_id for p in self.ports]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{self.module_id}: duplicate port ids")
        for key, param in self.parameters.items():
            if key != param.name:
                raise ValueError(f"{self.module_id}: parameter key {key} != name {param.name}")
        return self


class NetMember(_Strict):
    module_id: str
    port_id: str


class TopologyNet(_Strict):
    """模块之间的连接：一个网络对应一组 (module, port) 端点。"""

    net_id: str
    net_class: NetClass
    members: list[NetMember] = Field(min_length=1)
    note: str = ""

    @model_validator(mode="after")
    def _unique_members(self) -> "TopologyNet":
        if not NET_ID_RE.match(self.net_id):
            raise ValueError(f"invalid net id: {self.net_id!r}")
        seen = {(m.module_id, m.port_id) for m in self.members}
        if len(seen) != len(self.members):
            raise ValueError(f"{self.net_id}: duplicate members")
        return self


class ValidationRule(_Strict):
    rule_id: str
    description: str
    severity: Severity
    applies_to: list[str] = Field(default_factory=list)


class MissingParam(_Strict):
    name: str
    required_by: Literal["applicability", "parameter", "binding"] = "parameter"
    reason: MissingReason = "NOT_PROVIDED"

    @model_validator(mode="after")
    def _name(self) -> "MissingParam":
        if self.name.startswith("one_of:"):
            if not self.name[len("one_of:") :]:
                raise ValueError("one_of missing group is empty")
        elif not PARAM_NAME_RE.match(self.name):
            raise ValueError(f"invalid missing parameter name: {self.name!r}")
        return self


class Provenance(_Strict):
    source: Literal["REQUIREMENT_IR", "STRUCTURED_INPUT"]
    requirement_ir_sha256: str | None = None
    requirement_family: str | None = None
    input_sha256: str = Field(min_length=64, max_length=64)

    @model_validator(mode="after")
    def _source_fields(self) -> "Provenance":
        if self.source == "REQUIREMENT_IR":
            if not self.requirement_ir_sha256:
                raise ValueError("REQUIREMENT_IR provenance requires requirement_ir_sha256")
        elif self.requirement_ir_sha256 is not None:
            raise ValueError("STRUCTURED_INPUT provenance must not carry requirement_ir_sha256")
        return self


class TopologyIR(_Strict):
    schema_version: str = SCHEMA_VERSION
    topology_ir_version: str = TOPOLOGY_IR_VERSION
    family_id: str
    family_version: str
    category: FamilyCategory
    status: Status
    ports: list[Port] = Field(default_factory=list)
    modules: list[Module] = Field(default_factory=list)
    connections: list[TopologyNet] = Field(default_factory=list)
    conditions: dict[str, ParamValue] = Field(default_factory=dict)
    parameters: dict[str, ParamValue] = Field(default_factory=dict)
    validation_rules: list[ValidationRule] = Field(default_factory=list)
    unsupported_conditions: list[str] = Field(default_factory=list)
    missing: list[MissingParam] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unsupported_reason: str | None = None
    provenance: Provenance
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "TopologyIR":
        for name in ("conditions", "parameters"):
            payload = getattr(self, name)
            for key, param in payload.items():
                if key != param.name:
                    raise ValueError(f"{name} key {key} != name {param.name}")
        module_ids = [m.module_id for m in self.modules]
        if len(module_ids) != len(set(module_ids)):
            raise ValueError("duplicate module ids")
        known = set(module_ids)
        ports_by_module = {m.module_id: {p.port_id for p in m.ports} for m in self.modules}
        for net in self.connections:
            for member in net.members:
                if member.module_id not in known:
                    raise ValueError(f"net {net.net_id} references unknown module {member.module_id}")
                if member.port_id not in ports_by_module[member.module_id]:
                    raise ValueError(
                        f"net {net.net_id} references unknown port {member.module_id}.{member.port_id}"
                    )
        net_ids = [n.net_id for n in self.connections]
        if len(net_ids) != len(set(net_ids)):
            raise ValueError("duplicate net ids")
        port_ids = [p.port_id for p in self.ports]
        if len(port_ids) != len(set(port_ids)):
            raise ValueError("duplicate topology port ids")
        # 一个 (module, port) 只能归属一个网络，否则 NetlistPlan 会把同一引脚放进多个网络。
        pin_owner: dict[tuple[str, str], str] = {}
        for net in self.connections:
            for member in net.members:
                key = (member.module_id, member.port_id)
                if key in pin_owner:
                    raise ValueError(
                        f"port {member.module_id}.{member.port_id} appears in both "
                        f"{pin_owner[key]} and {net.net_id}"
                    )
                pin_owner[key] = net.net_id
        connected_modules = {member.module_id for net in self.connections for member in net.members}
        if self.status in ("SUPPORTED", "NEEDS_INPUT"):
            orphan = sorted(known - connected_modules)
            if orphan:
                raise ValueError(f"modules not connected to any net: {orphan}")
        if self.status == "SUPPORTED":
            if self.missing:
                raise ValueError("SUPPORTED topology must not carry missing parameters")
            if self.unsupported_reason is not None:
                raise ValueError("SUPPORTED topology must not carry unsupported_reason")
            if not self.ports:
                raise ValueError("SUPPORTED topology requires external ports")
            if not self.modules or not self.connections:
                raise ValueError("SUPPORTED topology requires modules and connections")
        elif self.status == "NEEDS_INPUT":
            if not self.missing:
                raise ValueError("NEEDS_INPUT topology requires missing parameters")
            if self.unsupported_reason is not None:
                raise ValueError("NEEDS_INPUT topology must not carry unsupported_reason")
            if not self.ports:
                raise ValueError("NEEDS_INPUT topology requires external ports")
            if not self.modules or not self.connections:
                raise ValueError("NEEDS_INPUT topology must still contain the structural draft")
        else:
            if not self.unsupported_reason:
                raise ValueError("UNSUPPORTED topology requires unsupported_reason")
            if self.modules or self.connections:
                raise ValueError("UNSUPPORTED topology must not fabricate modules/connections")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()


class CandidateEvaluation(_Strict):
    family_id: str
    family_version: str
    category: FamilyCategory
    status: Status
    reasons: list[str] = Field(default_factory=list)
    missing: list[MissingParam] = Field(default_factory=list)
    topology_ir: TopologyIR | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "CandidateEvaluation":
        if self.status == "UNSUPPORTED":
            if not self.reasons:
                raise ValueError("UNSUPPORTED candidate requires reasons")
            if self.topology_ir is not None and self.topology_ir.status != "UNSUPPORTED":
                raise ValueError("UNSUPPORTED candidate must not carry a supported topology IR")
        else:
            if self.topology_ir is None:
                raise ValueError(f"{self.status} candidate requires topology_ir")
            if self.topology_ir.family_id != self.family_id:
                raise ValueError("candidate family_id != topology_ir.family_id")
            if self.topology_ir.status != self.status:
                raise ValueError("candidate status != topology_ir.status")
            if self.missing != self.topology_ir.missing:
                raise ValueError("candidate missing != topology_ir.missing")
        return self


class CandidateSet(_Strict):
    schema_version: str = SCHEMA_VERSION
    topology_ir_version: str = TOPOLOGY_IR_VERSION
    requirement_sha256: str = Field(min_length=64, max_length=64)
    provenance_source: Literal["REQUIREMENT_IR", "STRUCTURED_INPUT"]
    function: str
    overall_status: Status
    candidates: list[CandidateEvaluation] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "CandidateSet":
        ids = [c.family_id for c in self.candidates]
        if ids != sorted(ids):
            raise ValueError("candidates must be sorted by family_id")
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate candidate family ids")
        expected = "UNSUPPORTED"
        if any(c.status == "SUPPORTED" for c in self.candidates):
            expected = "SUPPORTED"
        elif any(c.status == "NEEDS_INPUT" for c in self.candidates):
            expected = "NEEDS_INPUT"
        if self.overall_status != expected:
            raise ValueError(
                f"overall_status {self.overall_status} != aggregate {expected}"
            )
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()


class StructuredParam(_Strict):
    """结构化输入参数：必须携带显式来源，禁止无依据的默认值。"""

    value: Any
    unit: str | None = None
    evidence_ref: str = Field(min_length=1)


class StructuredRequirement(_Strict):
    function: str
    params: dict[str, StructuredParam] = Field(default_factory=dict)
    note: str = ""

    @model_validator(mode="after")
    def _keys(self) -> "StructuredRequirement":
        if not self.function:
            raise ValueError("function must not be empty")
        for key, item in self.params.items():
            if not PARAM_NAME_RE.match(key):
                raise ValueError(f"invalid structured parameter name: {key!r}")
            if not item.evidence_ref.strip():
                raise ValueError(f"{key}: evidence_ref must not be empty")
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
    "CandidateEvaluation",
    "CandidateSet",
    "ConversionStatus",
    "FamilyCategory",
    "MissingParam",
    "Module",
    "ModuleRole",
    "NetClass",
    "NetMember",
    "ParamSource",
    "ParamStatus",
    "ParamValue",
    "Port",
    "Provenance",
    "SCHEMA_VERSION",
    "Status",
    "StructuredParam",
    "StructuredRequirement",
    "TOPOLOGY_IR_VERSION",
    "TopologyIR",
    "TopologyNet",
    "ValidationRule",
    "canonical_json",
]
