"""S2：555 无稳态拓扑 → 预期网表（NetlistPlan）。

拓扑是固定模板（与 docs/eda_m3_design.md 7.4 一致），但每个引脚编号与
引脚名都必须来自 ComponentSpec（进而来自真实库符号）。模板不直接写 EDA
调用，也不允许模型静默改拓扑。
"""
from __future__ import annotations

import hashlib
import json

from .models import (
    ComponentPlan,
    ComponentSpec,
    NetSpec,
    NetlistPlan,
    NetlistSummary,
    PinRef,
    Requirement,
)

# (net, class, [(refdes, pin_number, template_role)], rationale, evidence)
TOPOLOGY_555 = (
    (
        "5V",
        "power",
        (("U1", "8", "VCC"), ("U1", "4", "RESET"), ("R1", "1", "pin1")),
        "5V 电源：为 555 VCC 与 RESET 供电，并经 R1 向定时电容充电。",
        "555 astable reference topology; pin roles from EDA symbol (U1.8=VCC, U1.4=RESET).",
    ),
    (
        "GND",
        "ground",
        (("U1", "1", "GND"), ("C1", "2", "pin2"), ("C2", "2", "pin2"), ("LED1", "2", "K")),
        "地网络：555 GND、定时/去耦电容回流端、LED 阴极（真实库引脚 2=K）。",
        "555 astable reference topology; LED pin 2 is K per EDA symbol.",
    ),
    (
        "N_DIS",
        "signal",
        (("R1", "2", "pin2"), ("R2", "1", "pin1"), ("U1", "7", "DISCH")),
        "放电节点：R1 与 R2 的公共点接 555 DISCH，放电路径经过 R2。",
        "555 astable reference topology (R1 between VCC and DISCH, R2 between DISCH and TRIG/THRES).",
    ),
    (
        "N_TRIG",
        "signal",
        (("R2", "2", "pin2"), ("U1", "2", "TRIG"), ("U1", "6", "THRES"), ("C1", "1", "pin1")),
        "定时节点：TRIG 与 THRES 短接，接 R2 与定时电容 C1，形成阈值反馈。",
        "555 astable reference topology (TRIG tied to THRES and C1).",
    ),
    (
        "N_CTRL",
        "signal",
        (("U1", "5", "CONT"), ("C2", "1", "pin1")),
        "控制端旁路：C2 从 CONT 接 GND，抑制控制端噪声。",
        "NE555 datasheet recommendation: 10nF from CONT to GND.",
    ),
    (
        "N_OUT",
        "signal",
        (("U1", "3", "OUT"), ("R3", "1", "pin1")),
        "输出节点：555 OUT 驱动 LED 限流电阻 R3。",
        "555 astable reference topology (OUT drives LED series resistor).",
    ),
    (
        "N_LED",
        "signal",
        (("R3", "2", "pin2"), ("LED1", "1", "A")),
        "LED 阳极节点：R3 另一端接 LED 阳极（真实库引脚 1=A）。",
        "LED pin 1 is A (anode) per EDA symbol; current returns through GND.",
    ),
)

_TIMER_ROLE_PINS = {
    "1": "GND",
    "2": "TRIG",
    "3": "OUT",
    "4": "RESET",
    "5": "CONT",
    "6": "THRES",
    "7": "DISCH",
    "8": "VCC",
}


def _pin_key(ref: str) -> tuple[str, int, str]:
    refdes, _, number = ref.partition(".")
    return (refdes, int(number) if number.isdigit() else 10**9, number)


def netlist_sha256(nets: list[NetSpec], no_connect: list[PinRef]) -> str:
    payload = {
        "nets": {n.name: sorted(p.pin for p in n.pins) for n in nets},
        "no_connect": sorted(p.pin for p in no_connect),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_netlist(req: Requirement, component_plan: ComponentPlan) -> NetlistPlan:
    by_refdes: dict[str, ComponentSpec] = {c.refdes: c for c in component_plan.components}
    nets: list[NetSpec] = []
    for name, net_class, members, rationale, evidence in TOPOLOGY_555:
        pins: list[PinRef] = []
        for refdes, number, template_role in members:
            comp = by_refdes[refdes]
            pin = next((p for p in comp.pins if p.number == number), None)
            if pin is None:
                raise ValueError(f"topology references missing pin {refdes}.{number}")
            if comp.role == "timer" and _TIMER_ROLE_PINS.get(number) != pin.name:
                raise ValueError(f"timer pin {refdes}.{number} name {pin.name!r} != expected {_TIMER_ROLE_PINS[number]!r}")
            if comp.role == "led" and pin.name != template_role:
                raise ValueError(f"LED pin {refdes}.{number} name {pin.name!r} != expected {template_role!r}")
            role = pin.function_role if pin.function_role != "passive" else template_role
            pins.append(PinRef(pin=f"{refdes}.{number}", role=role))
        pins.sort(key=lambda p: _pin_key(p.pin))
        nets.append(NetSpec(name=name, net_class=net_class, pins=pins, rationale=rationale, evidence=evidence))

    no_connect: list[PinRef] = []
    refdes_list = sorted(by_refdes)
    pin_count = sum(len(n.pins) for n in nets)
    return NetlistPlan(
        design_title=req.title,
        components=refdes_list,
        nets=nets,
        no_connect=no_connect,
        summary=NetlistSummary(
            component_count=len(component_plan.components),
            net_count=len(nets),
            pin_count=pin_count,
            no_connect_count=len(no_connect),
        ),
        expected_netlist_sha256=netlist_sha256(nets, no_connect),
    )


__all__ = ["TOPOLOGY_555", "build_netlist", "netlist_sha256"]
