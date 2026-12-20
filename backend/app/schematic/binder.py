"""M4.4.1 真实器件绑定：Topology IR → NetlistPlan → SchematicPlan。

所有 UUID 与引脚号来自 ``devices.DEVICES``（真实 EDA 捕获）。
任何缺失、角色不符、引脚不存在或引脚名不符都会返回 ``BLOCKED`` /
``BINDING_REQUIRED``，绝不猜测或补齐。
"""
from __future__ import annotations

from .cases import BindingCase
from .devices import DEVICES
from .models import (
    BindingResult,
    BindingSpec,
    BoundPin,
    SchematicComponent,
    SchematicPlan,
)
from app.topology_ir.netlist import ModuleBinding, to_netlist_plan

# 端口 → 允许的真实符号引脚名（大小写不敏感、忽略空格）。
_EXPECTED_PIN_NAMES: dict[str, dict[str, set[str]]] = {
    "timer_555": {
        "VCC": {"vcc"},
        "GND": {"gnd"},
        "TRIG": {"trig"},
        "OUT": {"out"},
        "RESET": {"reset"},
        "CONT": {"cont"},
        "THRES": {"thres"},
        "DISCH": {"disch"},
    },
    "led": {"A": {"a"}, "K": {"k"}},
    "opamp": {
        "VINP": {"in+", "inp", "noninvertinginput"},
        "VINN": {"in-", "inn", "invertinginput"},
        "VOUT": {"out", "output"},
        "VCC": {"v+", "vcc", "vdd"},
        "GND": {"v-", "gnd", "vss", "vee"},
    },
}


def _norm_name(text: str) -> str:
    return text.replace(" ", "").replace("−", "-").lower()


def _pin_name_matches(role: str, port_id: str, pin_name: str) -> bool:
    expected = _EXPECTED_PIN_NAMES.get(role, {}).get(port_id)
    if not expected:
        return True  # 两端无源器件只校验编号与焊盘映射
    normalized = _norm_name(pin_name)
    return normalized in {_norm_name(item) for item in expected}


def _blocked(case: BindingCase, reason: str) -> BindingResult:
    return BindingResult(status="BLOCKED", case_id=case.case_id, family_id=case.family_id, reasons=[reason])


def bind_case(case: BindingCase) -> BindingResult:
    ir = case.topology_ir()
    if ir.status != "SUPPORTED":
        return _blocked(case, f"topology status is {ir.status}; real binding requires SUPPORTED")

    modules = {module.module_id: module for module in ir.modules}
    specs: dict[str, BindingSpec] = {}
    for spec in case.specs:
        if spec.module_id in specs:
            return _blocked(case, f"duplicate binding for module {spec.module_id}")
        if spec.module_id not in modules:
            return _blocked(case, f"binding for unknown module {spec.module_id}")
        specs[spec.module_id] = spec
    missing_modules = sorted(set(modules) - set(specs))
    if missing_modules:
        return BindingResult(
            status="BINDING_REQUIRED",
            case_id=case.case_id,
            family_id=case.family_id,
            missing=[f"module:{m}" for m in missing_modules],
        )

    refdes_seen: dict[str, str] = {}
    for module_id, spec in specs.items():
        if spec.refdes in refdes_seen:
            return _blocked(
                case,
                f"refdes {spec.refdes} used by both {refdes_seen[spec.refdes]} and {module_id}",
            )
        refdes_seen[spec.refdes] = module_id

    bindings: list[ModuleBinding] = []
    components: list[SchematicComponent] = []
    for module_id in sorted(modules):
        module = modules[module_id]
        spec = specs[module_id]
        device = DEVICES.get(spec.device_key)
        if device is None:
            return _blocked(case, f"{spec.refdes}: unknown real device {spec.device_key}")
        if device.role != module.role:
            return _blocked(
                case,
                f"{spec.refdes}: device role {device.role} != topology module role {module.role}",
            )

        module_ports = {port.port_id for port in module.ports}
        extra_ports = sorted(set(spec.pin_map) - module_ports)
        if extra_ports:
            return _blocked(case, f"{spec.refdes}: pin_map contains unknown ports {extra_ports}")
        missing_ports = sorted(module_ports - set(spec.pin_map))
        if missing_ports:
            return BindingResult(
                status="BINDING_REQUIRED",
                case_id=case.case_id,
                family_id=case.family_id,
                missing=[f"port:{module_id}.{port}" for port in missing_ports],
            )

        bound: list[BoundPin] = []
        for port_id in sorted(module_ports):
            pin_number = spec.pin_map[port_id]
            try:
                pin = device.pin(pin_number)
            except KeyError:
                return _blocked(
                    case,
                    f"{spec.refdes}: pin {pin_number} for {port_id} does not exist on {device.key}",
                )
            if pin_number not in {pad.number for pad in device.pads}:
                return _blocked(case, f"{spec.refdes}: pin {pin_number} has no footprint pad")
            if not _pin_name_matches(device.role, port_id, pin.name):
                return _blocked(
                    case,
                    f"{spec.refdes}: port {port_id} maps to pin {pin_number} named {pin.name!r}, "
                    "which does not match the topology port",
                )
            bound.append(BoundPin(port_id=port_id, pin=pin_number, pin_name=pin.name))

        bindings.append(ModuleBinding(module_id=module_id, refdes=spec.refdes, pin_map=dict(spec.pin_map)))
        components.append(
            SchematicComponent(
                module_id=module_id,
                refdes=spec.refdes,
                role=device.role,
                device_key=device.key,
                device_uuid=device.device_uuid,
                library_uuid=device.library_uuid,
                symbol_uuid=device.symbol_uuid,
                footprint_uuid=device.footprint_uuid,
                symbol_name=device.symbol_name,
                footprint_name=device.footprint_name,
                value=spec.value,
                supplier_part=device.supplier_part,
                pins=bound,
                placement=spec.placement,
                note=spec.note,
            )
        )

    conversion = to_netlist_plan(ir, bindings)
    if conversion.status != "NETLIST_PLAN_READY" or conversion.netlist_plan is None:
        if conversion.status == "BINDING_REQUIRED":
            return BindingResult(
                status="BINDING_REQUIRED",
                case_id=case.case_id,
                family_id=case.family_id,
                missing=conversion.unresolved,
            )
        return _blocked(case, "; ".join(conversion.reasons) or "netlist conversion blocked")

    netlist = conversion.netlist_plan
    net_names = {net.name for net in netlist.nets}
    invalid_external = sorted(set(case.external_nets) - net_names)
    if invalid_external:
        return _blocked(case, f"external nets not in NetlistPlan: {invalid_external}")

    plan = SchematicPlan(
        case_id=case.case_id,
        family_id=ir.family_id,
        topology_ir_sha256=ir.sha256(),
        netlist_plan=netlist,
        components=sorted(components, key=lambda c: c.refdes),
        external_nets=list(case.external_nets),
        no_connect=[],
        status="PASS",
        notes=list(case.notes),
    ).finalize()
    return BindingResult(status="BOUND", case_id=case.case_id, family_id=ir.family_id, plan=plan)


__all__ = ["bind_case"]
