"""Topology IR → NetlistPlan（M4.2 规划级转换）。

转换只使用调用方显式提供的真实引脚绑定：
- 绑定缺失 → ``BINDING_REQUIRED``，不生成 NetlistPlan；
- 拓扑未达 SUPPORTED → ``BLOCKED``；
- 绝不猜测器件引脚编号，也不执行 EDA。

绑定的来源可以是 M3.4 已验证的真实库引脚（见 ``bindings.py``），
也可以是后续 M4.4 的器件选型结果。
"""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.planning.models import (
    NetSpec,
    NetlistPlan,
    NetlistSummary,
    PinRef,
)
from app.planning.netlist import netlist_sha256

from .schema import ConversionStatus, TopologyIR

_MODULE_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*[0-9]+$")
_PORT_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_PIN_RE = re.compile(r"^[A-Za-z0-9]+$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModuleBinding(_Strict):
    module_id: str
    refdes: str
    pin_map: dict[str, str]

    @model_validator(mode="after")
    def _validate(self) -> "ModuleBinding":
        if not _MODULE_ID_RE.match(self.module_id):
            raise ValueError(f"invalid module_id: {self.module_id!r}")
        if not _MODULE_ID_RE.match(self.refdes):
            raise ValueError(f"invalid refdes: {self.refdes!r}")
        for port_id, pin in self.pin_map.items():
            if not _PORT_ID_RE.match(port_id):
                raise ValueError(f"invalid port id: {port_id!r}")
            if not _PIN_RE.match(pin):
                raise ValueError(f"invalid pin identifier: {pin!r}")
        return self


class ConversionResult(_Strict):
    status: ConversionStatus
    family_id: str
    netlist_plan: NetlistPlan | None = None
    unresolved: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "ConversionResult":
        if self.status == "NETLIST_PLAN_READY":
            if self.netlist_plan is None:
                raise ValueError("NETLIST_PLAN_READY requires netlist_plan")
            if self.reasons or self.unresolved:
                raise ValueError("NETLIST_PLAN_READY must not carry unresolved items")
        elif self.status == "BINDING_REQUIRED":
            if self.netlist_plan is not None:
                raise ValueError("BINDING_REQUIRED must not carry a netlist_plan")
            if not self.unresolved:
                raise ValueError("BINDING_REQUIRED requires unresolved bindings")
        else:
            if self.netlist_plan is not None:
                raise ValueError("BLOCKED must not carry a netlist_plan")
            if not self.reasons:
                raise ValueError("BLOCKED requires reasons")
        return self


def _pin_key(ref: PinRef) -> tuple[str, int, str]:
    refdes, _, pin = ref.pin.partition(".")
    return (refdes, int(pin) if pin.isdigit() else 10**9, pin)


def to_netlist_plan(ir: TopologyIR, bindings: list[ModuleBinding]) -> ConversionResult:
    if ir.status != "SUPPORTED":
        return ConversionResult(
            status="BLOCKED",
            family_id=ir.family_id,
            reasons=[f"topology status is {ir.status}; NetlistPlan requires SUPPORTED"],
        )

    by_module: dict[str, ModuleBinding] = {}
    for binding in bindings:
        if binding.module_id in by_module:
            return ConversionResult(
                status="BLOCKED",
                family_id=ir.family_id,
                reasons=[f"duplicate binding for module {binding.module_id}"],
            )
        by_module[binding.module_id] = binding

    module_ids = {m.module_id for m in ir.modules}
    extra = sorted(set(by_module) - module_ids)
    if extra:
        return ConversionResult(
            status="BLOCKED",
            family_id=ir.family_id,
            reasons=[f"bindings for unknown modules: {extra}"],
        )

    refdes_owner: dict[str, str] = {}
    for module_id, binding in by_module.items():
        if binding.refdes in refdes_owner:
            return ConversionResult(
                status="BLOCKED",
                family_id=ir.family_id,
                reasons=[
                    f"refdes {binding.refdes} used by both "
                    f"{refdes_owner[binding.refdes]} and {module_id}"
                ],
            )
        refdes_owner[binding.refdes] = module_id

    needed: list[tuple[str, str]] = []
    for net in ir.connections:
        for member in net.members:
            pair = (member.module_id, member.port_id)
            if pair not in needed:
                needed.append(pair)

    unresolved: list[str] = []
    for module_id, port_id in sorted(needed):
        binding = by_module.get(module_id)
        if binding is None:
            unresolved.append(f"module:{module_id}")
        elif port_id not in binding.pin_map:
            unresolved.append(f"port:{module_id}.{port_id}")
    if unresolved:
        return ConversionResult(
            status="BINDING_REQUIRED",
            family_id=ir.family_id,
            unresolved=sorted(set(unresolved)),
        )

    nets: list[NetSpec] = []
    for net in sorted(ir.connections, key=lambda n: n.net_id):
        pins: list[PinRef] = []
        for member in net.members:
            binding = by_module[member.module_id]
            pins.append(
                PinRef(pin=f"{binding.refdes}.{binding.pin_map[member.port_id]}", role=member.port_id)
            )
        pins.sort(key=_pin_key)
        nets.append(
            NetSpec(
                name=net.net_id,
                net_class=net.net_class,
                pins=pins,
                rationale=net.note or f"{net.net_id} 来自 Topology IR {ir.family_id}",
                evidence=f"topology_ir_sha256={ir.sha256()};family={ir.family_id};net={net.net_id}",
            )
        )

    pin_count = sum(len(n.pins) for n in nets)
    plan = NetlistPlan(
        design_title=f"{ir.family_id} v{ir.family_version}",
        components=sorted(binding.refdes for binding in by_module.values()),
        nets=nets,
        no_connect=[],
        summary=NetlistSummary(
            component_count=len(by_module),
            net_count=len(nets),
            pin_count=pin_count,
            no_connect_count=0,
        ),
        expected_netlist_sha256=netlist_sha256(nets, []),
    )
    return ConversionResult(status="NETLIST_PLAN_READY", family_id=ir.family_id, netlist_plan=plan)


__all__ = ["ConversionResult", "ModuleBinding", "to_netlist_plan"]
