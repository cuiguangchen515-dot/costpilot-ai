"""M3.1：需求 → 计划（Requirement / ComponentSpec / NetlistPlan）验收测试。

固定案例：5V NE555 无稳态 LED 闪烁器。
本文件同时覆盖正常路径、计划级负向样例（短接/断连/悬空/孤立网络）与
JSON 落盘/重载/回放一致性。
"""
from __future__ import annotations

import json

import pytest

from app.adapters.easyeda.contract import EDA_RULES, EdaResultError, unwrap_ok_value
from app.planning.checker import validate_plan
from app.planning.library import CATALOG_PATH, load_catalog
from app.planning.models import NetSpec, PinRef
from app.planning.pipeline import (
    ARTIFACTS,
    generate_plan,
    reload_bundle,
    write_artifacts,
)
from app.planning.requirement_parser import RequirementParseError, parse_requirement

INPUT_TEXT = (
    "设计一个 5V 供电的 555 无稳态多谐振荡器，驱动一颗红色 LED 以约 1Hz 闪烁。"
    "要求使用真实可采购器件，生成可在嘉立创EDA专业版中打开、编辑、保存的原理图，并给出验证报告。"
)

EXPECTED_NETS = {
    "5V": {"U1.8", "U1.4", "R1.1"},
    "GND": {"U1.1", "C1.2", "C2.2", "LED1.2"},
    "N_DIS": {"R1.2", "R2.1", "U1.7"},
    "N_TRIG": {"R2.2", "U1.2", "U1.6", "C1.1"},
    "N_CTRL": {"U1.5", "C2.1"},
    "N_OUT": {"U1.3", "R3.1"},
    "N_LED": {"R3.2", "LED1.1"},
}

EXPECTED_PARTS = {
    "U1": ("C504549", "NE555"),
    "R1": ("C859094", "10kΩ"),
    "R2": ("C23231", "68kΩ"),
    "R3": ("C22962", "220Ω"),
    "C1": ("C15850", "10uF"),
    "C2": ("C57112", "10nF"),
    "LED1": ("C2286", ""),
}


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(CATALOG_PATH)


@pytest.fixture(scope="module")
def plan_result(catalog):
    return generate_plan(INPUT_TEXT, catalog)


# --------------------------------------------------------------------------- #
# S0 需求解析
# --------------------------------------------------------------------------- #
def test_555_requirement_parsed():
    req = parse_requirement(INPUT_TEXT)
    assert req.status == "OK"
    assert req.open_questions == []
    assert req.supply.voltage_v == 5.0
    assert req.constraints.acceptance.frequency_min_hz == 0.5
    assert req.constraints.acceptance.frequency_max_hz == 2.0
    assert req.outputs[0].type == "visual"
    rules = {e.rule for e in req.extraction}
    assert "regex:supply_voltage" in rules
    assert "regex:frequency" in rules
    assert "keyword:led_red" in rules
    # 不应把“设计一个”误识别为 LED 数量
    qty = [e for e in req.extraction if e.field == "outputs.quantity"]
    assert qty and qty[0].matched_text == "一颗"


def test_requirement_is_deterministic():
    assert parse_requirement(INPUT_TEXT) == parse_requirement(INPUT_TEXT)


def test_missing_details_needs_review(catalog):
    result = generate_plan("设计一个 555 无稳态多谐振荡器，驱动红色 LED 闪烁。", catalog)
    assert result.requirement.status == "NEEDS_REVIEW"
    assert result.report.verdict == "NEEDS_REVIEW"
    assert result.component_plan is None
    assert result.netlist_plan is None
    assert len(result.requirement.open_questions) >= 2


def test_unsupported_input_rejected():
    with pytest.raises(RequirementParseError) as exc:
        parse_requirement("设计一个 LED 闪烁器")
    assert "555" in str(exc.value)


# --------------------------------------------------------------------------- #
# S1 器件选型
# --------------------------------------------------------------------------- #
def test_component_selection_binds_real_library(plan_result):
    plan = plan_result.component_plan
    assert plan is not None
    assert {c.refdes for c in plan.components} == set(EXPECTED_PARTS)
    for c in plan.components:
        supplier_part, value = EXPECTED_PARTS[c.refdes]
        assert c.supplier_part == supplier_part
        assert c.parameters.value == value
        assert c.library.device_uuid
        assert c.library.symbol_uuid
        assert c.library.footprint_uuid
        assert c.mapping.numbers_equal is True
        assert len(c.pins) == c.mapping.symbol_pin_count
        assert all(p.pad_number in c.mapping.footprint_pad_numbers for p in c.pins)
        assert c.selection_rationale and c.evidence
    assert all(check.status == "PASS" for check in plan.checks)
    # 真实库 LED 引脚为 1=A、2=K（不能按封装名称想当然）
    led = next(c for c in plan.components if c.refdes == "LED1")
    assert {p.number: p.name for p in led.pins} == {"1": "A", "2": "K"}


def test_selection_analysis_meets_acceptance(plan_result):
    a = plan_result.component_plan.analysis
    acc = plan_result.requirement.constraints.acceptance
    assert acc.frequency_min_hz <= a.computed_frequency_hz <= acc.frequency_max_hz
    assert acc.duty_min_pct <= a.computed_duty_pct <= acc.duty_max_pct
    assert acc.led_current_min_ma <= a.led_current_min_ma
    assert a.led_current_max_ma <= acc.led_current_max_ma
    assert a.r2_selected_ohm == 68000.0
    assert a.r3_selected_ohm == 220.0


# --------------------------------------------------------------------------- #
# S2 网表规划
# --------------------------------------------------------------------------- #
def test_netlist_matches_expected_topology(plan_result):
    netlist = plan_result.netlist_plan
    assert netlist is not None
    actual = {n.name: {p.pin for p in n.pins} for n in netlist.nets}
    assert actual == EXPECTED_NETS
    assert netlist.summary.component_count == 7
    assert netlist.summary.net_count == 7
    assert netlist.summary.pin_count == 20
    assert netlist.summary.no_connect_count == 0
    assert len(netlist.expected_netlist_sha256) == 64
    # LED 极性：阴极 2=K 接 GND，阳极 1=A 接 N_LED
    assert "LED1.2" in actual["GND"]
    assert "LED1.1" in actual["N_LED"]


def test_netlist_pin_references_all_real(plan_result):
    comps = {c.refdes: {p.number for p in c.pins} for c in plan_result.component_plan.components}
    for n in plan_result.netlist_plan.nets:
        for p in n.pins:
            refdes, _, number = p.pin.partition(".")
            assert number in comps[refdes]


# --------------------------------------------------------------------------- #
# S3 计划级校验
# --------------------------------------------------------------------------- #
def test_plan_validation_passes(plan_result):
    report = plan_result.report
    assert report.verdict == "PASS"
    assert report.scope == "PLAN_ONLY"
    assert report.summary.checks_total == 19
    assert report.summary.checks_failed == 0
    assert report.summary.pins_total == 20
    assert report.summary.pins_assigned == 20
    assert report.summary.pins_floating == 0
    assert report.summary.nets_singleton == 0
    assert report.summary.pins_in_multiple_nets == 0
    assert "M3.3" in " ".join(report.limitations)


def _report_after_mutation(plan_result, catalog, mutate):
    netlist = plan_result.netlist_plan.model_copy(deep=True)
    mutate(netlist)
    return validate_plan(plan_result.requirement, plan_result.component_plan, netlist, catalog)


def _failed(report) -> set[str]:
    return {c.check_id for c in report.checks if c.status == "FAIL"}


def test_short_circuit_is_detected(plan_result, catalog):
    def mutate(netlist):
        netlist.nets[1].pins.append(PinRef(pin="U1.8", role="VCC"))  # GND 中混入 5V

    report = _report_after_mutation(plan_result, catalog, mutate)
    assert report.verdict == "FAIL"
    assert "P4.pin_single_net" in _failed(report)
    assert "P8.power_ground_short" in _failed(report)


def test_open_connection_is_detected(plan_result, catalog):
    def mutate(netlist):
        trig = next(n for n in netlist.nets if n.name == "N_TRIG")
        trig.pins = [p for p in trig.pins if p.pin != "U1.2"]

    report = _report_after_mutation(plan_result, catalog, mutate)
    assert report.verdict == "FAIL"
    assert "P6.no_floating_pins" in _failed(report)
    assert "P11.required_connections" in _failed(report)


def test_floating_pin_is_detected(plan_result, catalog):
    def mutate(netlist):
        gnd = next(n for n in netlist.nets if n.name == "GND")
        gnd.pins = [p for p in gnd.pins if p.pin != "C2.2"]

    report = _report_after_mutation(plan_result, catalog, mutate)
    assert report.verdict == "FAIL"
    assert "P6.no_floating_pins" in _failed(report)


def test_singleton_net_is_detected(plan_result, catalog):
    def mutate(netlist):
        netlist.nets.append(
            NetSpec(
                name="N_ORPHAN",
                net_class="signal",
                pins=[PinRef(pin="C2.1", role="pin1")],
                rationale="negative test",
                evidence="negative test",
            )
        )

    report = _report_after_mutation(plan_result, catalog, mutate)
    assert report.verdict == "FAIL"
    assert "P10.net_min_two_pins" in _failed(report)
    assert report.summary.nets_singleton == 1


def test_unknown_pin_is_detected(plan_result, catalog):
    def mutate(netlist):
        netlist.nets[5].pins.append(PinRef(pin="U1.99", role="VCC"))

    report = _report_after_mutation(plan_result, catalog, mutate)
    assert report.verdict == "FAIL"
    assert "P3.pin_exists" in _failed(report)


# --------------------------------------------------------------------------- #
# 持久化 / 可回放 / 合同约束
# --------------------------------------------------------------------------- #
def test_artifacts_are_byte_deterministic_and_reloadable(tmp_path, catalog):
    r1 = generate_plan(INPUT_TEXT, catalog)
    r2 = generate_plan(INPUT_TEXT, catalog)
    out1, out2 = tmp_path / "run1", tmp_path / "run2"
    h1 = write_artifacts(r1, out1)
    h2 = write_artifacts(r2, out2)
    assert h1 == h2
    for name in ARTIFACTS:
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()
    reload_info = reload_bundle(out1, catalog)
    assert reload_info["loaded"] is True
    assert reload_info["model_equal"] is True
    assert reload_info["bytes_equal"] is True
    assert reload_info["replay_bytes_equal"] is True
    assert reload_info["replay_differences"] == []


def test_needs_review_artifacts_round_trip(tmp_path, catalog):
    result = generate_plan("设计一个 555 无稳态多谐振荡器，驱动红色 LED 闪烁。", catalog)
    out = tmp_path / "review"
    write_artifacts(result, out)
    assert (out / "requirement.json").exists()
    assert not (out / "components.json").exists()
    reload_info = reload_bundle(out, catalog)
    assert reload_info["model_equal"] is True
    assert reload_info["replay_bytes_equal"] is True


def test_catalog_snapshot_is_real_and_complete(catalog):
    assert len(catalog.devices) == 8
    for d in catalog.devices:
        assert d.device_uuid and d.symbol_uuid and d.footprint_uuid
        assert d.supplier_part.startswith("C")
        assert d.mapping.numbers_equal is True
        assert d.mapping.symbol_pin_count == len(d.pins)
        assert d.mapping.footprint_pad_count == len(d.pads)
    ne555 = catalog.by_key("NE555")
    assert len(ne555.pins) == 8
    assert {p.number: p.name for p in ne555.pins}["8"] == "VCC"


def test_eda_contract_unwrap_and_rules():
    assert unwrap_ok_value({"ok": True, "value": {"x": 1}}) == {"x": 1}
    with pytest.raises(EdaResultError):
        unwrap_ok_value({"ok": False, "error": {"code": "X"}})
    # M3.3/M3.4 已将合约扩展到 R1–R9（见 docs/eda_m3_3_design.md 第 8 节、
    # docs/eda_m3_4_design.md REG-6）；此处按当前冻结合约断言完整集合。
    ids = {r.id for r in EDA_RULES}
    assert ids == {f"R{i}" for i in range(1, 10)}
    assert any("batchSearchDevices" in r.statement for r in EDA_RULES)
    rules = {r.id: r for r in EDA_RULES}
    assert "device_uuid" in rules["R7"].statement
    assert "LINE/WIRE" in rules["R8"].statement
    assert "lineGroup" in rules["R9"].statement


def test_saved_plan_json_contains_expected_sections(plan_result, tmp_path):
    write_artifacts(plan_result, tmp_path)
    req = json.loads((tmp_path / "requirement.json").read_text(encoding="utf-8"))
    comp = json.loads((tmp_path / "components.json").read_text(encoding="utf-8"))
    net = json.loads((tmp_path / "netlist_plan.json").read_text(encoding="utf-8"))
    rep = json.loads((tmp_path / "validation_report.json").read_text(encoding="utf-8"))
    assert req["schema_version"] == "1.0"
    assert comp["analysis"]["computed_frequency_hz"] == 0.986301
    assert net["summary"]["pin_count"] == 20
    assert rep["verdict"] == "PASS"
    assert rep["scope"] == "PLAN_ONLY"
