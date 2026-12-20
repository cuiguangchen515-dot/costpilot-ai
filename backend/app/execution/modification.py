"""M4.4.4 局部修改的变更计划与期望网表重建。

只修改单个器件或单条引脚连接，不重建工程；输出：
- 修改后的 ``SchematicPlan``（作为复验真值）；
- ``ChangePlan``（操作、影响网络、影响器件、是否需局部重布）。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.planning.models import NetlistPlan, NetlistSummary, NetSpec, PinRef
from app.schematic.devices import DEVICES
from app.schematic.models import SchematicComponent, SchematicPlan
from app.topology_ir.netlist import netlist_sha256


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChangeOperation(_Strict):
    op: Literal["REPLACE_COMPONENT", "MOVE_PIN_NET"]
    refdes: str
    old_device_key: str = ""
    new_device_key: str = ""
    old_value: str = ""
    new_value: str = ""
    pin: str = ""
    from_net: str = ""
    to_net: str = ""


class ChangePlan(_Strict):
    schema_version: str = "1.0"
    change_id: str
    case_id: str
    title: str
    base_plan_sha256: str
    operations: list[ChangeOperation] = Field(min_length=1)
    affected_nets: list[str]
    affected_components: list[str]
    components_preserved: int
    requires_rewire: bool
    expected_netlist_sha256: str
    modified_plan_sha256: str
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "ChangePlan":
        if self.components_preserved < 0:
            raise ValueError("components_preserved must be >= 0")
        return self


def _rebuild_netlist(plan: NetlistPlan, nets: dict[str, list[PinRef]]) -> NetlistPlan:
    old_by_name = {net.name: net for net in plan.nets}
    specs: list[NetSpec] = []
    for name in sorted(nets):
        pins = nets[name]
        if not pins:
            continue
        old = old_by_name.get(name)
        specs.append(
            NetSpec(
                name=name,
                net_class=old.net_class if old else ("ground" if name.upper() == "GND" else "signal"),
                pins=sorted(pins, key=lambda p: p.pin),
                rationale=old.rationale if old else "M4.4.4 局部修改新增连接",
                evidence=old.evidence if old else "M4.4.4 change_net",
            )
        )
    pin_count = sum(len(n.pins) for n in specs) + len(plan.no_connect)
    return NetlistPlan(
        design_title=plan.design_title,
        components=list(plan.components),
        nets=specs,
        no_connect=list(plan.no_connect),
        rules=plan.rules,
        summary=NetlistSummary(
            component_count=len(plan.components),
            net_count=len(specs),
            pin_count=pin_count,
            no_connect_count=len(plan.no_connect),
        ),
        expected_netlist_sha256=netlist_sha256(specs, plan.no_connect),
    )


def _new_plan(plan: SchematicPlan, *, components=None, netlist: NetlistPlan | None = None) -> SchematicPlan:
    data = plan.model_dump(mode="json")
    if components is not None:
        data["components"] = [c.model_dump(mode="json") for c in components]
    if netlist is not None:
        data["netlist_plan"] = netlist.model_dump(mode="json")
    data["plan_sha256"] = ""
    return SchematicPlan(**data).finalize()


def replace_component(
    plan: SchematicPlan,
    refdes: str,
    new_device_key: str,
    *,
    new_value: str | None = None,
    change_id: str,
    title: str,
    requires_rewire: bool = False,
    new_device=None,
) -> tuple[SchematicPlan, ChangePlan]:
    old = next((c for c in plan.components if c.refdes == refdes), None)
    if old is None:
        raise KeyError(f"{refdes} not in plan")
    new_device = new_device or DEVICES[new_device_key]
    if new_device.key != new_device_key:
        raise ValueError(f"device key mismatch: {new_device.key} != {new_device_key}")
    if new_device.role != old.role:
        raise ValueError(f"{refdes}: role mismatch {new_device.role} != {old.role}")
    pin_numbers = {p.pin for p in old.pins}
    if not pin_numbers <= new_device.pin_numbers():
        raise ValueError(f"{refdes}: new device lacks pins {sorted(pin_numbers - new_device.pin_numbers())}")
    names = {p.pin: p.pin_name for p in old.pins}
    for pin in new_device.pins:
        if pin.number in names and names[pin.number].strip().upper() != pin.name.strip().upper():
            raise ValueError(f"{refdes}: pin {pin.number} name changed {names[pin.number]} -> {pin.name}")
    replaced = old.model_copy(
        update={
            "device_key": new_device.key,
            "device_uuid": new_device.device_uuid,
            "library_uuid": new_device.library_uuid,
            "symbol_uuid": new_device.symbol_uuid,
            "footprint_uuid": new_device.footprint_uuid,
            "symbol_name": new_device.symbol_name,
            "footprint_name": new_device.footprint_name,
            "value": new_value or new_device.value,
            "supplier_part": new_device.supplier_part,
        }
    )
    components = [replaced if c.refdes == refdes else c for c in plan.components]
    modified = _new_plan(plan, components=components)
    affected = sorted(
        {net.name for net in plan.netlist_plan.nets if any(p.pin.startswith(refdes + ".") for p in net.pins)}
    )
    change = ChangePlan(
        change_id=change_id,
        case_id=plan.case_id,
        title=title,
        base_plan_sha256=plan.plan_sha256,
        operations=[
            ChangeOperation(
                op="REPLACE_COMPONENT",
                refdes=refdes,
                old_device_key=old.device_key,
                new_device_key=new_device.key,
                old_value=old.value,
                new_value=modified.components[[c.refdes for c in modified.components].index(refdes)].value,
            )
        ],
        affected_nets=affected,
        affected_components=[refdes],
        components_preserved=len(plan.components) - 1,
        requires_rewire=requires_rewire,
        expected_netlist_sha256=modified.netlist_plan.expected_netlist_sha256,
        modified_plan_sha256=modified.plan_sha256,
        notes=["器件替换不改变计划网表；若符号引脚几何变化，需要局部重布受影响网络。"],
    )
    return modified, change


def move_pin_net(
    plan: SchematicPlan,
    refdes: str,
    pin: str,
    to_net: str,
    *,
    change_id: str,
    title: str,
) -> tuple[SchematicPlan, ChangePlan]:
    target_pin = f"{refdes}.{pin}"
    old_net = ""
    role = ""
    nets: dict[str, list[PinRef]] = {net.name: list(net.pins) for net in plan.netlist_plan.nets}
    for net in plan.netlist_plan.nets:
        for pref in net.pins:
            if pref.pin == target_pin:
                old_net = net.name
                role = pref.role
    if not old_net:
        raise ValueError(f"pin {target_pin} not found in netlist")
    if old_net == to_net:
        raise ValueError("source and target net are identical")
    if to_net not in nets:
        raise ValueError(f"target net {to_net} not in plan")
    nets[old_net] = [p for p in nets[old_net] if p.pin != target_pin]
    nets[to_net] = [p for p in nets[to_net] if p.pin != target_pin] + [PinRef(pin=target_pin, role=role or "signal")]
    netlist = _rebuild_netlist(plan.netlist_plan, nets)
    modified = _new_plan(plan, netlist=netlist)
    change = ChangePlan(
        change_id=change_id,
        case_id=plan.case_id,
        title=title,
        base_plan_sha256=plan.plan_sha256,
        operations=[
            ChangeOperation(
                op="MOVE_PIN_NET",
                refdes=refdes,
                pin=pin,
                from_net=old_net,
                to_net=to_net,
            )
        ],
        affected_nets=sorted({old_net, to_net}),
        affected_components=[refdes],
        components_preserved=len(plan.components),
        requires_rewire=True,
        expected_netlist_sha256=modified.netlist_plan.expected_netlist_sha256,
        modified_plan_sha256=modified.plan_sha256,
        notes=["只改一条引脚归属：删除源网络导线，重建源网络短引线与目标网络连接。"],
    )
    return modified, change


def change_to_dict(change: ChangePlan) -> dict[str, Any]:
    return change.model_dump(mode="json")


__all__ = [
    "ChangeOperation",
    "ChangePlan",
    "change_to_dict",
    "move_pin_net",
    "replace_component",
]
