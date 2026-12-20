"""M4.4.2 通用正交布线器专项测试。

使用 M4.4.2 真实 EDA 运行捕获的引脚坐标与 SchematicPlan 离线复算，
验证 H1–H5 预检、引脚覆盖、正交性与确定性；不再次调用 EDA。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.execution.cli import InvalidInputError
from app.execution.generic_router import plan_generic
from app.execution.schematic_router import nets_from_plan, pins_from_components, precheck

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(__file__).parent / "fixtures" / "m4_4_2"
CASES = [
    "m4_4_1_555_blinker",
    "m4_4_1_rc_lowpass",
    "m4_4_1_opamp_non_inverting",
]


def _load(case: str):
    case_dir = RUN / "cases" / case
    placement = json.loads((case_dir / "placement.json").read_text(encoding="utf-8"))
    plan = json.loads((case_dir / "schematic_plan.json").read_text(encoding="utf-8"))
    return placement["components"], plan["netlist_plan"]


@pytest.mark.parametrize("case", CASES)
def test_real_placement_routes_are_hard_conflict_free(case: str) -> None:
    components, netlist = _load(case)
    wire_plan = plan_generic(netlist, components)
    report = wire_plan["precheck"]
    assert report["ok"], report["hard_conflicts"]
    assert not report["hard_conflicts"]
    assert report["counts"]["nets"] == len(netlist["nets"])
    assert report["counts"]["paths"] >= len(netlist["nets"])


@pytest.mark.parametrize("case", CASES)
def test_every_pin_is_on_its_own_net_and_segments_orthogonal(case: str) -> None:
    components, netlist = _load(case)
    wire_plan = plan_generic(netlist, components)
    pins = pins_from_components(components)
    nets = nets_from_plan(netlist)
    routes = wire_plan["routes"]
    assert sorted(r["net"] for r in routes) == sorted(nets)
    for route in routes:
        segments = [(a, b) for path in route["paths"] for a, b in zip(path, path[1:])]
        assert segments, route["net"]
        for a, b in segments:
            assert a[0] == b[0] or a[1] == b[1], (route["net"], a, b)
            assert a != b
    # 每个引脚必须落在本网络某条线段上。
    for route in routes:
        segments = [(a, b) for path in route["paths"] for a, b in zip(path, path[1:])]
        for spec in nets[route["net"]]:
            ref, number = spec.split(".")
            px, py = pins[ref][number]
            assert any(
                (a[0] == b[0] == px and min(a[1], b[1]) <= py <= max(a[1], b[1]))
                or (a[1] == b[1] == py and min(a[0], b[0]) <= px <= max(a[0], b[0]))
                for a, b in segments
            ), (route["net"], spec)


def test_routing_is_deterministic() -> None:
    components, netlist = _load("m4_4_1_555_blinker")
    first = plan_generic(netlist, components)
    second = plan_generic(netlist, components)
    assert first["routes"] == second["routes"]
    assert first["precheck"]["hard_conflicts"] == second["precheck"]["hard_conflicts"]


def test_unknown_pin_is_rejected() -> None:
    components, netlist = _load("m4_4_1_rc_lowpass")
    broken = json.loads(json.dumps(netlist))
    broken["nets"][0]["pins"][0]["pin"] = "R1.9"
    with pytest.raises(InvalidInputError):
        plan_generic(broken, components)
