"""S3：计划级校验（PLAN_ONLY）。

检查的是"计划内部是否自洽、是否绑定真实库、是否覆盖拓扑要求"。
这不是真实电气验证：短接/断连的最终判定要等 M3.3 读取 EDA 实际网表。
"""
from __future__ import annotations

import hashlib
import json

from .library import LibraryCatalog
from .models import (
    CheckResult,
    ComponentPlan,
    ComponentSpec,
    NetSpec,
    NetlistPlan,
    PinSpec,
    Requirement,
    ValidationReport,
    ValidationSummary,
)
from .netlist import TOPOLOGY_555, netlist_sha256

POWER_ROLES = {"VCC", "VDD", "VIN", "AVCC", "DVCC", "POWER_IN"}
GROUND_ROLES = {"GND", "VSS", "AGND", "DGND", "GROUND"}
OUTPUT_ROLES = {"OUT", "OUTPUT"}

LIMITATIONS = [
    "PLAN_ONLY：本阶段未创建真实导线/PCB，也未读取 EDA 实际网表；真实电气正确性验证在 M3.3。",
    "ERC 已被 M2.1 证明不能检出短接/断连，因此不作为判据，也不在本阶段调用。",
    "引脚电气方向来自库符号的编号/名称；当前系统库 direction 均为 Undefined，本校验不依赖它。",
    "参数计算使用库快照与数据手册典型值（VOH、Vf），未做热漂移/容差 Monte Carlo。",
    "冻结库快照是 M3.1 的输入事实；库更新后必须重新抓取并复核 UUID/引脚映射。",
]


def plan_sha256(req: Requirement, comp_plan: ComponentPlan, netlist: NetlistPlan) -> str:
    payload = {
        "requirement": req.model_dump(mode="json"),
        "components": comp_plan.model_dump(mode="json"),
        "netlist": netlist.model_dump(mode="json"),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _pin_index(component_plan: ComponentPlan) -> tuple[dict[str, PinSpec], dict[str, ComponentSpec]]:
    pins: dict[str, PinSpec] = {}
    comps: dict[str, ComponentSpec] = {}
    for c in component_plan.components:
        comps[c.refdes] = c
        for p in c.pins:
            pins[f"{c.refdes}.{p.number}"] = p
    return pins, comps


def _net_of(pin_ref: str, nets: list[NetSpec]) -> str | None:
    for n in nets:
        if any(p.pin == pin_ref for p in n.pins):
            return n.name
    return None


def _is_power(role: str) -> bool:
    return role.strip().upper() in POWER_ROLES


def _is_ground(role: str) -> bool:
    return role.strip().upper() in GROUND_ROLES


def validate_plan(
    req: Requirement,
    comp_plan: ComponentPlan,
    netlist: NetlistPlan,
    catalog: LibraryCatalog,
) -> ValidationReport:
    checks: list[CheckResult] = []

    def add(cid: str, title: str, ok: bool, detail: str, evidence: list[str] | None = None) -> None:
        checks.append(
            CheckResult(
                check_id=cid,
                title=title,
                status="PASS" if ok else "FAIL",
                detail=detail,
                evidence=evidence or [],
            )
        )

    pins, comps = _pin_index(comp_plan)
    net_names = [n.name for n in netlist.nets]

    # P0 需求门禁
    add(
        "P0.requirement_ready",
        "需求无未决问题",
        not req.open_questions,
        "open_questions=" + json.dumps(req.open_questions, ensure_ascii=False),
        [f"status={req.status}"],
    )

    # P1 组件集合一致
    plan_refdes = sorted(netlist.components)
    comp_refdes = sorted(comps)
    add(
        "P1.component_set",
        "网表组件集合与选型一致",
        plan_refdes == comp_refdes and len(plan_refdes) == len(set(plan_refdes)),
        f"netlist={plan_refdes}; components={comp_refdes}",
    )

    # P2 网络名唯一
    add(
        "P2.net_names_unique",
        "网络名唯一",
        len(net_names) == len(set(net_names)),
        f"nets={net_names}",
    )

    # P3 所有引脚引用真实存在
    unknown = [p.pin for n in netlist.nets for p in n.pins if p.pin not in pins]
    unknown += [p.pin for p in netlist.no_connect if p.pin not in pins]
    add(
        "P3.pin_exists",
        "所有引脚引用来自真实器件引脚表",
        not unknown,
        f"unknown pins={unknown}",
    )

    # P4 引脚唯一归属（短接/重复归属）
    membership: dict[str, list[str]] = {}
    for n in netlist.nets:
        for p in n.pins:
            membership.setdefault(p.pin, []).append(n.name)
    multi = {k: v for k, v in membership.items() if len(v) > 1}
    add(
        "P4.pin_single_net",
        "每个引脚最多属于一个网络",
        not multi,
        f"pins in multiple nets={multi}",
        [f"{k} -> {v}" for k, v in sorted(multi.items())],
    )

    # P5 no_connect 合法性
    nc_set = {p.pin for p in netlist.no_connect}
    bad_nc = sorted(p for p in nc_set if p not in pins or p in membership)
    add(
        "P5.no_connect_valid",
        "no-connect 引脚真实存在且不参与网络",
        not bad_nc,
        f"invalid no_connect={bad_nc}",
    )

    # P6 悬空引脚
    all_pins = set(pins)
    assigned = set(membership)
    floating = sorted(all_pins - assigned - nc_set)
    add(
        "P6.no_floating_pins",
        "所有器件引脚均已连接或显式 no-connect",
        not floating,
        f"floating pins={floating}",
        floating,
    )

    # P7 电源/地引脚必须连接
    power_pins = sorted(p for p, spec in pins.items() if _is_power(spec.function_role))
    ground_pins = sorted(p for p, spec in pins.items() if _is_ground(spec.function_role))
    unconnected_power = [p for p in power_pins if p not in membership]
    unconnected_ground = [p for p in ground_pins if p not in membership]
    add(
        "P7.power_ground_connected",
        "电源/地引脚必须连接",
        not unconnected_power and not unconnected_ground,
        f"unconnected power={unconnected_power}; ground={unconnected_ground}",
    )

    # P8 电源-地短接
    shorts: list[str] = []
    for n in netlist.nets:
        roles = [pins[p.pin].function_role for p in n.pins if p.pin in pins]
        if any(_is_power(r) for r in roles) and any(_is_ground(r) for r in roles):
            shorts.append(n.name)
    add(
        "P8.power_ground_short",
        "电源与地不得落入同一网络",
        not shorts,
        f"short nets={shorts}",
        shorts,
    )

    # P9 输出冲突
    output_conflicts: list[str] = []
    for n in netlist.nets:
        outs = [p.pin for p in n.pins if p.pin in pins and pins[p.pin].function_role.strip().upper() in OUTPUT_ROLES]
        if len(outs) > 1:
            output_conflicts.append(f"{n.name}: {outs}")
    add(
        "P9.output_conflict",
        "同一网络不得直接并联多个输出",
        not output_conflicts,
        f"conflicts={output_conflicts}",
    )

    # P10 单引脚网络（孤立网络）
    singleton = [n.name for n in netlist.nets if len(n.pins) < 2]
    add(
        "P10.net_min_two_pins",
        "每个网络至少连接 2 个引脚",
        not singleton,
        f"singleton nets={singleton}",
        singleton,
    )

    # P11 模板要求的连通性（计划级"断连"）
    missing_pairs: list[str] = []
    for name, _cls, members, _rationale, _evidence in TOPOLOGY_555:
        if name not in net_names:
            missing_pairs.append(f"missing net {name}")
            continue
        refs = [f"{refdes}.{number}" for refdes, number, _ in members]
        for i in range(len(refs)):
            for j in range(i + 1, len(refs)):
                a, b = refs[i], refs[j]
                if _net_of(a, netlist.nets) != name or _net_of(b, netlist.nets) != name:
                    missing_pairs.append(f"{a} <-> {b} not both in {name}")
    add(
        "P11.required_connections",
        "555 拓扑要求的连接全部存在",
        not missing_pairs,
        f"missing connections={missing_pairs}",
        missing_pairs[:20],
    )

    # P12 网络集合与模板一致
    template_names = [t[0] for t in TOPOLOGY_555]
    missing_nets = [n for n in template_names if n not in net_names]
    extra_nets = [n for n in net_names if n not in template_names]
    add(
        "P12.net_set",
        "网络集合与 555 模板一致",
        not missing_nets and not extra_nets,
        f"missing={missing_nets}; extra={extra_nets}",
    )

    # P13 LED 极性（真实库引脚语义）
    gnd_net = next((n for n in netlist.nets if n.name == "GND"), None)
    led_net = next((n for n in netlist.nets if n.name == "N_LED"), None)
    gnd_pins = {p.pin for p in gnd_net.pins} if gnd_net else set()
    led_pins = {p.pin for p in led_net.pins} if led_net else set()
    led_ok = "LED1.2" in gnd_pins and "LED1.1" in led_pins
    add(
        "P13.led_polarity",
        "LED 阴极接 GND、阳极接限流电阻",
        led_ok,
        f"GND has LED1.2={('LED1.2' in gnd_pins)}; N_LED has LED1.1={('LED1.1' in led_pins)}",
        ["library pin 1=A (anode), 2=K (cathode)"],
    )

    # P14 真实库绑定
    binding_errors: list[str] = []
    for c in comp_plan.components:
        match = next((d for d in catalog.devices if d.device_uuid == c.library.device_uuid), None)
        if match is None:
            binding_errors.append(f"{c.refdes}: device {c.library.device_uuid} not in catalog")
            continue
        if (match.manufacturer_part, match.supplier_part, match.symbol_uuid, match.footprint_uuid) != (
            c.part_number,
            c.supplier_part,
            c.library.symbol_uuid,
            c.library.footprint_uuid,
        ):
            binding_errors.append(f"{c.refdes}: part/symbol/footprint mismatch vs catalog")
        catalog_pins = sorted((p.number, p.name) for p in match.pins)
        spec_pins = sorted((p.number, p.name) for p in c.pins)
        if catalog_pins != spec_pins:
            binding_errors.append(f"{c.refdes}: pin table {spec_pins} != catalog {catalog_pins}")
        if not c.mapping.numbers_equal:
            binding_errors.append(f"{c.refdes}: symbol/footprint numbers_equal=false")
    add(
        "P14.library_binding",
        "每个器件绑定真实库记录且引脚/封装映射一致",
        not binding_errors,
        f"errors={binding_errors}",
        binding_errors,
    )

    # P15 选型门禁
    failed_selection = [c.check_id for c in comp_plan.checks if c.status != "PASS"]
    add(
        "P15.selection_checks",
        "选型计算与参数完整性检查全部通过",
        not failed_selection,
        f"failed selection checks={failed_selection}",
    )

    # P16 可追溯性
    trace_errors: list[str] = []
    if not req.extraction:
        trace_errors.append("requirement has no extraction evidence")
    for c in comp_plan.components:
        if not c.selection_rationale.strip() or not c.evidence:
            trace_errors.append(f"{c.refdes}: missing rationale/evidence")
    for n in netlist.nets:
        if not n.rationale.strip() or not n.evidence.strip():
            trace_errors.append(f"net {n.name}: missing rationale/evidence")
    add(
        "P16.traceability",
        "需求/选型/连接均有来源或依据",
        not trace_errors,
        f"errors={trace_errors}",
    )

    # P17 网表哈希
    recomputed = netlist_sha256(netlist.nets, netlist.no_connect)
    add(
        "P17.netlist_hash",
        "预期网表哈希可复算",
        recomputed == netlist.expected_netlist_sha256,
        f"recomputed={recomputed}; declared={netlist.expected_netlist_sha256}",
    )

    # P18 summary 一致性
    pin_total = sum(len(c.pins) for c in comp_plan.components)
    summary_ok = (
        netlist.summary.component_count == len(comp_plan.components)
        and netlist.summary.net_count == len(netlist.nets)
        and netlist.summary.pin_count == sum(len(n.pins) for n in netlist.nets)
        and netlist.summary.no_connect_count == len(netlist.no_connect)
    )
    add(
        "P18.summary_consistent",
        "网表 summary 与实际计数一致",
        summary_ok,
        (
            f"expected components={len(comp_plan.components)} nets={len(netlist.nets)} "
            f"pins={sum(len(n.pins) for n in netlist.nets)} nc={len(netlist.no_connect)}; "
            f"declared={netlist.summary.model_dump()}"
        ),
    )

    checks_failed = sum(1 for c in checks if c.status == "FAIL")
    checks_warned = sum(1 for c in checks if c.status == "WARN")
    summary = ValidationSummary(
        checks_total=len(checks),
        checks_passed=sum(1 for c in checks if c.status == "PASS"),
        checks_failed=checks_failed,
        checks_warned=checks_warned,
        pins_total=pin_total,
        pins_assigned=len(assigned & all_pins),
        pins_no_connect=len(nc_set & all_pins),
        pins_floating=len(floating),
        nets_total=len(netlist.nets),
        nets_singleton=len(singleton),
        pins_in_multiple_nets=len(multi),
    )
    if req.open_questions:
        verdict = "NEEDS_REVIEW"
    elif checks_failed:
        verdict = "FAIL"
    else:
        verdict = "PASS"
    return ValidationReport(
        verdict=verdict,
        checks=checks,
        summary=summary,
        expected_netlist_sha256=netlist.expected_netlist_sha256,
        plan_sha256=plan_sha256(req, comp_plan, netlist),
        limitations=LIMITATIONS,
    )


__all__ = ["LIMITATIONS", "plan_sha256", "validate_plan"]
