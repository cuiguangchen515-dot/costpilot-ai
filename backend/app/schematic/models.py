"""M4.4.1 真实器件绑定与 SchematicPlan 数据契约。

边界：
- 器件 UUID / 符号 / 封装 / 引脚编号只来自真实 EDA 库捕获（见 ``devices.py``）；
- 本模块不猜测 UUID、不推导引脚坐标、不执行 EDA 写操作；
- ``SchematicPlan`` 是 M4.4.2 真实放置与布线的唯一输入。
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.planning.models import NetlistPlan, PinRef
from app.topology_ir.schema import canonical_json

SCHEMA_VERSION = "1.0"
PLAN_VERSION = "m4.4.1-r1"
UUID_RE = re.compile(r"^[0-9a-f]{32}$")
MODULE_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*[0-9]+$")
PORT_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
PIN_RE = re.compile(r"^[A-Za-z0-9]+$")

DeviceRole = Literal["timer_555", "resistor", "capacitor", "led", "opamp", "comparator", "bjt_npn"]
DeviceSource = Literal["CATALOG", "LIVE_EDA"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PinInfo(_Strict):
    number: str
    name: str

    @model_validator(mode="after")
    def _valid(self) -> "PinInfo":
        if not PIN_RE.match(self.number):
            raise ValueError(f"invalid pin number: {self.number!r}")
        if not self.name:
            raise ValueError("pin name must not be empty")
        return self


class PadInfo(_Strict):
    number: str
    shape: str = ""


class RealDevice(_Strict):
    """真实 EDA 库器件快照；UUID 必须为 32 位小写十六进制。"""

    key: str
    role: DeviceRole
    device_uuid: str
    library_uuid: str
    symbol_uuid: str
    footprint_uuid: str
    symbol_name: str
    footprint_name: str
    value: str
    manufacturer_part: str = ""
    supplier_part: str = ""
    pins: list[PinInfo] = Field(min_length=1)
    pads: list[PadInfo] = Field(min_length=1)
    source: DeviceSource
    evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _truthful(self) -> "RealDevice":
        for name in ("device_uuid", "library_uuid", "symbol_uuid", "footprint_uuid"):
            if not UUID_RE.match(getattr(self, name)):
                raise ValueError(f"{self.key}: {name} is not a real 32-hex UUID")
        numbers = [p.number for p in self.pins]
        if len(numbers) != len(set(numbers)):
            raise ValueError(f"{self.key}: duplicate pin numbers")
        pad_numbers = [p.number for p in self.pads]
        if len(pad_numbers) != len(set(pad_numbers)):
            raise ValueError(f"{self.key}: duplicate pad numbers")
        if sorted(numbers) != sorted(pad_numbers):
            raise ValueError(
                f"{self.key}: symbol pins and footprint pads do not match "
                f"({numbers} != {pad_numbers})"
            )
        if self.footprint_uuid == self.symbol_uuid:
            raise ValueError(f"{self.key}: symbol and footprint UUID must differ")
        if not self.evidence:
            raise ValueError(f"{self.key}: real device requires capture evidence")
        if not self.value.strip():
            raise ValueError(f"{self.key}: value must not be empty")
        return self

    def pin(self, number: str) -> PinInfo:
        for item in self.pins:
            if item.number == number:
                return item
        raise KeyError(number)

    def pin_numbers(self) -> set[str]:
        return {p.number for p in self.pins}


class Placement(_Strict):
    x: float
    y: float
    rotation: int = 0
    mirror: bool = False

    @model_validator(mode="after")
    def _finite(self) -> "Placement":
        import math

        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("placement coordinates must be finite")
        if self.rotation % 90 != 0:
            raise ValueError("rotation must be a multiple of 90")
        return self


class BindingSpec(_Strict):
    """把一个拓扑模块绑定到真实器件与真实引脚。"""

    module_id: str
    refdes: str
    device_key: str
    value: str
    pin_map: dict[str, str]
    placement: Placement
    note: str = ""

    @model_validator(mode="after")
    def _format(self) -> "BindingSpec":
        if not MODULE_ID_RE.match(self.module_id):
            raise ValueError(f"invalid module_id: {self.module_id!r}")
        if not MODULE_ID_RE.match(self.refdes):
            raise ValueError(f"invalid refdes: {self.refdes!r}")
        if not self.value.strip():
            raise ValueError(f"{self.refdes}: value must not be empty")
        if not self.pin_map:
            raise ValueError(f"{self.refdes}: pin_map must not be empty")
        for port, pin in self.pin_map.items():
            if not PORT_ID_RE.match(port):
                raise ValueError(f"{self.refdes}: invalid port id {port!r}")
            if not PIN_RE.match(pin):
                raise ValueError(f"{self.refdes}: invalid pin {pin!r}")
        if len(set(self.pin_map.values())) != len(self.pin_map):
            raise ValueError(f"{self.refdes}: same pin assigned to multiple ports")
        return self


class BoundPin(_Strict):
    port_id: str
    pin: str
    pin_name: str


class SchematicComponent(_Strict):
    module_id: str
    refdes: str
    role: DeviceRole
    device_key: str
    device_uuid: str
    library_uuid: str
    symbol_uuid: str
    footprint_uuid: str
    symbol_name: str
    footprint_name: str
    value: str
    supplier_part: str = ""
    pins: list[BoundPin] = Field(min_length=1)
    placement: Placement
    note: str = ""


class SchematicPlan(_Strict):
    schema_version: str = SCHEMA_VERSION
    plan_version: str = PLAN_VERSION
    case_id: str
    family_id: str
    topology_ir_sha256: str = Field(min_length=64, max_length=64)
    netlist_plan: NetlistPlan
    components: list[SchematicComponent] = Field(min_length=1)
    external_nets: list[str] = Field(default_factory=list)
    no_connect: list[PinRef] = Field(default_factory=list)
    status: Literal["PASS", "BLOCKED"] = "PASS"
    notes: list[str] = Field(default_factory=list)
    plan_sha256: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "SchematicPlan":
        refdes = [c.refdes for c in self.components]
        if len(refdes) != len(set(refdes)):
            raise ValueError("duplicate refdes in SchematicPlan")
        if sorted(refdes) != sorted(self.netlist_plan.components):
            raise ValueError("SchematicPlan components != NetlistPlan components")
        net_names = {n.name for n in self.netlist_plan.nets}
        missing = [n for n in self.external_nets if n not in net_names]
        if missing:
            raise ValueError(f"external nets not present in NetlistPlan: {missing}")
        # 每个 NetlistPlan 引脚都必须能在组件绑定中找到。
        available = {
            f"{c.refdes}.{p.pin}" for c in self.components for p in c.pins
        }
        for net in self.netlist_plan.nets:
            for pin in net.pins:
                if pin.pin not in available:
                    raise ValueError(f"net {net.name} references unbound pin {pin.pin}")
        return self

    def _payload(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        data.pop("plan_sha256", None)
        return data

    def canonical(self) -> str:
        return canonical_json(self._payload())

    def compute_sha256(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()

    def finalize(self) -> "SchematicPlan":
        if not self.plan_sha256:
            object.__setattr__(self, "plan_sha256", self.compute_sha256())
        return self


class BindingResult(_Strict):
    status: Literal["BOUND", "BINDING_REQUIRED", "BLOCKED"]
    case_id: str
    family_id: str
    plan: SchematicPlan | None = None
    missing: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "BindingResult":
        if self.status == "BOUND":
            if self.plan is None:
                raise ValueError("BOUND requires plan")
            if self.missing or self.reasons:
                raise ValueError("BOUND must not carry missing/reasons")
        elif self.status == "BINDING_REQUIRED":
            if self.plan is not None or not self.missing:
                raise ValueError("BINDING_REQUIRED requires missing and no plan")
        else:
            if self.plan is not None or not self.reasons:
                raise ValueError("BLOCKED requires reasons and no plan")
        return self


__all__ = [
    "PLAN_VERSION",
    "SCHEMA_VERSION",
    "BindingResult",
    "BindingSpec",
    "BoundPin",
    "PadInfo",
    "PinInfo",
    "Placement",
    "RealDevice",
    "SchematicComponent",
    "SchematicPlan",
]
