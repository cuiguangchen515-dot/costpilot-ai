"""M4.4.1 真实器件绑定专项测试。

覆盖：真实 UUID/引脚/焊盘一致性、三角色案例绑定、NetlistPlan 生成、
角色/引脚/端口错误拒绝、确定性与 Topology IR 不可变性。
"""
from __future__ import annotations

import dataclasses

import pytest

from app.schematic import (
    CASES,
    CASE_555,
    CASE_OPAMP,
    CASE_RC,
    DEVICES,
    BindingSpec,
    bind_case,
)
from app.schematic.models import Placement


def _rebind(spec: BindingSpec, **updates) -> BindingSpec:
    return spec.model_copy(update=updates)


def _replace_spec(case, module_id: str, new_spec: BindingSpec):
    specs = [new_spec if s.module_id == module_id else s for s in case.specs]
    return dataclasses.replace(case, specs=specs)


def test_all_devices_are_real_and_pin_pad_consistent() -> None:
    assert len(DEVICES) >= 10
    for key, dev in DEVICES.items():
        assert dev.key == key
        for uuid in (dev.device_uuid, dev.library_uuid, dev.symbol_uuid, dev.footprint_uuid):
            assert len(uuid) == 32 and all(c in "0123456789abcdef" for c in uuid), key
            assert set(uuid) != {"0"}, key
        assert sorted(p.number for p in dev.pins) == sorted(p.number for p in dev.pads), key
        assert dev.evidence, key
        assert dev.symbol_uuid != dev.footprint_uuid, key


def test_three_cases_bind_successfully() -> None:
    for case in CASES.values():
        result = bind_case(case)
        assert result.status == "BOUND", (case.case_id, result.reasons, result.missing)
        plan = result.plan
        assert plan is not None and plan.status == "PASS"
        assert plan.family_id == case.family_id
        assert plan.plan_sha256 and len(plan.plan_sha256) == 64
        assert plan.plan_sha256 == plan.compute_sha256()


def test_555_binding_uses_real_pins_and_nets() -> None:
    result = bind_case(CASE_555)
    plan = result.plan
    assert plan is not None
    assert len(plan.components) == 7
    assert {c.refdes for c in plan.components} == {"U1", "R1", "R2", "R3", "C1", "C2", "LED1"}
    u1 = next(c for c in plan.components if c.refdes == "U1")
    assert u1.device_uuid == DEVICES["NE555"].device_uuid
    assert {p.port_id: p.pin for p in u1.pins} == {
        "VCC": "8", "GND": "1", "TRIG": "2", "OUT": "3",
        "RESET": "4", "CONT": "5", "THRES": "6", "DISCH": "7",
    }
    nets = {n.name: {p.pin for p in n.pins} for n in plan.netlist_plan.nets}
    assert nets["N_TRIG"] == {"R2.2", "U1.2", "U1.6", "C1.1"}
    assert nets["5V"] == {"U1.8", "U1.4", "R1.1"}
    assert nets["GND"] == {"U1.1", "C1.2", "C2.2", "LED1.2"}
    assert plan.external_nets == ["5V", "GND"]


def test_rc_binding_nets() -> None:
    plan = bind_case(CASE_RC).plan
    assert plan is not None
    assert len(plan.components) == 2
    nets = {n.name: {p.pin for p in n.pins} for n in plan.netlist_plan.nets}
    assert nets == {
        "VIN": {"R1.1"},
        "VOUT": {"R1.2", "C1.1"},
        "GND": {"C1.2"},
    }
    assert plan.external_nets == ["VIN", "VOUT", "GND"]


def test_opamp_binding_uses_single_real_opamp_pins() -> None:
    plan = bind_case(CASE_OPAMP).plan
    assert plan is not None
    u1 = next(c for c in plan.components if c.refdes == "U1")
    assert u1.device_key == "OPAMP_TLV9061"
    assert {p.port_id: p.pin for p in u1.pins} == {
        "VINP": "3", "VINN": "4", "VOUT": "1", "VCC": "5", "GND": "2",
    }
    nets = {n.name: {p.pin for p in n.pins} for n in plan.netlist_plan.nets}
    assert nets["VIN"] == {"U1.3"}
    assert nets["FB"] == {"U1.4", "RF1.2", "RG1.1"}
    assert nets["VOUT"] == {"U1.1", "RF1.1"}
    assert nets["VCC"] == {"U1.5", "C1.1"}
    assert nets["GND"] == {"U1.2", "RG1.2", "C1.2"}


def test_role_mismatch_is_blocked() -> None:
    bad = BindingSpec(
        module_id="U1", refdes="U1", device_key="R_10K", value="10k",
        pin_map={"VCC": "1"}, placement=Placement(x=0, y=0),
    )
    case = _replace_spec(CASE_555, "U1", bad)
    result = bind_case(case)
    assert result.status == "BLOCKED"
    assert any("role" in reason for reason in result.reasons)


def test_nonexistent_pin_is_blocked() -> None:
    spec = next(s for s in CASE_RC.specs if s.module_id == "R1")
    bad = _rebind(spec, pin_map={"P1": "3", "P2": "2"})
    result = bind_case(_replace_spec(CASE_RC, "R1", bad))
    assert result.status == "BLOCKED"
    assert any("does not exist" in reason for reason in result.reasons)


def test_wrong_pin_name_is_blocked() -> None:
    spec = next(s for s in CASE_OPAMP.specs if s.module_id == "U1")
    bad = _rebind(spec, pin_map={**spec.pin_map, "VINP": "1"})  # 1 是 OUT，不是 IN+
    result = bind_case(_replace_spec(CASE_OPAMP, "U1", bad))
    assert result.status == "BLOCKED"
    assert any("does not match the topology port" in reason for reason in result.reasons)


def test_missing_module_requires_binding() -> None:
    case = dataclasses.replace(CASE_555, specs=[s for s in CASE_555.specs if s.module_id != "LED1"])
    result = bind_case(case)
    assert result.status == "BINDING_REQUIRED"
    assert result.missing == ["module:LED1"]


def test_missing_port_requires_binding() -> None:
    spec = next(s for s in CASE_555.specs if s.module_id == "U1")
    bad = _rebind(spec, pin_map={k: v for k, v in spec.pin_map.items() if k != "DISCH"})
    result = bind_case(_replace_spec(CASE_555, "U1", bad))
    assert result.status == "BINDING_REQUIRED"
    assert result.missing == ["port:U1.DISCH"]


def test_duplicate_refdes_is_blocked() -> None:
    spec = next(s for s in CASE_RC.specs if s.module_id == "C1")
    bad = _rebind(spec, refdes="R1")
    result = bind_case(_replace_spec(CASE_RC, "C1", bad))
    assert result.status == "BLOCKED"
    assert any("refdes R1" in reason for reason in result.reasons)


def test_unknown_device_is_blocked() -> None:
    spec = next(s for s in CASE_RC.specs if s.module_id == "R1")
    bad = _rebind(spec, device_key="FAKE_DEVICE")
    result = bind_case(_replace_spec(CASE_RC, "R1", bad))
    assert result.status == "BLOCKED"
    assert any("unknown real device" in reason for reason in result.reasons)


def test_invalid_external_net_is_blocked() -> None:
    case = dataclasses.replace(CASE_RC, external_nets=["NOT_A_NET"])
    result = bind_case(case)
    assert result.status == "BLOCKED"
    assert any("external nets" in reason for reason in result.reasons)


def test_binding_is_deterministic_and_does_not_mutate_topology() -> None:
    for case in CASES.values():
        ir1 = case.topology_ir()
        before = ir1.sha256()
        first = bind_case(case).plan
        second = bind_case(case).plan
        after = case.topology_ir().sha256()
        assert before == after
        assert first is not None and second is not None
        assert first.plan_sha256 == second.plan_sha256
        assert first.canonical() == second.canonical()
        assert first.topology_ir_sha256 == before


def test_plan_pins_all_exist_on_bound_components() -> None:
    for case in CASES.values():
        plan = bind_case(case).plan
        assert plan is not None
        available = {f"{c.refdes}.{p.pin}" for c in plan.components for p in c.pins}
        for net in plan.netlist_plan.nets:
            for pin in net.pins:
                assert pin.pin in available
        for component in plan.components:
            dev = DEVICES[component.device_key]
            assert {p.pin for p in component.pins} <= dev.pin_numbers()
