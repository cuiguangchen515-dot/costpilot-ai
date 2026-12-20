"""M4.3.1 参数计算引擎专项测试。

覆盖九族：合法输入、缺失输入、越界/不适用、确定性、容差区间、
未知器件参数传播、公式/单位/依据完整性，以及 Topology IR 接入。
"""
from __future__ import annotations

import pytest

from app.parameters import (
    DesignInput,
    calculate,
    calculate_from_inputs,
    e12_nearest,
)
from app.requirement_ir import FIXED_CASES, parse_ir
from app.topology_ir import generate_from_requirement_ir


def _design(**kwargs) -> dict[str, DesignInput]:
    return {
        name: DesignInput(name=name, value=value, unit=unit, source=f"test:datasheet:{name}")
        for name, (value, unit) in kwargs.items()
    }


VALID: dict[str, tuple[dict, dict]] = {
    "timing.astable_555": (
        {
            "power.rails[0].voltage": 5.0,
            "performance.frequency": 1.0,
            "performance.duty_cycle": 66.7,
            "io.outputs[0].type": "LED",
            "performance.output_current": 0.01,
        },
        {},
    ),
    "timing.astable_multivibrator": (
        {
            "power.rails[0].voltage": 5.0,
            "performance.frequency": 2.0,
            "io.outputs[0].type": "LED",
            "performance.output_current": 0.01,
        },
        {},
    ),
    "power.ldo_linear": (
        {
            "power.input.voltage_range": {"min": 4.75, "max": 5.25},
            "power.output.voltage": 3.3,
            "power.output.current": 0.5,
        },
        {
            "ldo.dropout_max": (1.3, "V"),
            "ldo.rth_ja": (80.0, "°C/W"),
            "ldo.ta": (25.0, "°C"),
        },
    ),
    "power.buck_basic": (
        {
            "power.input.voltage_range": {"min": 4.75, "max": 5.25},
            "power.output.voltage": 3.3,
            "power.output.current": 0.5,
        },
        {},
    ),
    "analog.opamp_non_inverting": (
        {
            "power.rails[0].voltage": 5.0,
            "performance.gain": 10.0,
            "io.inputs[0].range": {"min": 0.1, "max": 0.4},
            "io.outputs[0].load": 10000.0,
            "performance.bandwidth": 100000.0,
        },
        {},
    ),
    "analog.opamp_buffer": (
        {
            "power.rails[0].voltage": 5.0,
            "io.inputs[0].range": {"min": 0.5, "max": 3.5},
            "io.outputs[0].load": 10000.0,
            "performance.bandwidth": 100000.0,
        },
        {},
    ),
    "analog.lowpass_rc": (
        {
            "performance.cutoff_frequency": 1000.0,
            "io.inputs[0].source_impedance": 1000.0,
            "io.outputs[0].load": 100000.0,
        },
        {},
    ),
    "analog.comparator_threshold": (
        {
            "power.rails[0].voltage": 5.0,
            "performance.threshold_voltage": 2.5,
            "io.inputs[0].range": {"min": 0.0, "max": 5.0},
        },
        {},
    ),
    "switch.mosfet_low_side": (
        {
            "power.rails[0].voltage": 12.0,
            "performance.output_current": 0.5,
            "control.logic_voltage": 3.3,
            "io.outputs[0].type": "resistive_load",
        },
        {
            "mosfet.rds_on": (0.028, "ohm"),
            "mosfet.vgs_th_max": (1.45, "V"),
            "mosfet.rth_ja": (100.0, "°C/W"),
            "mosfet.ta": (25.0, "°C"),
        },
    ),
}


@pytest.mark.parametrize("family_id", sorted(VALID))
def test_valid_family_calculates(family_id: str) -> None:
    inputs, design = VALID[family_id]
    report = calculate_from_inputs(family_id, inputs, _design(**design))
    ok_results = [r for r in report.results if r.status == "OK"]
    assert report.status == "PASS", (family_id, report.status, report.constraints, report.unknowns)
    assert ok_results, f"{family_id} produced no values"
    for result in ok_results:
        assert result.unit
        assert result.formula_id and result.formula and result.basis
        assert result.steps or result.inputs, f"{result.name} lacks traceability"


@pytest.mark.parametrize("family_id", sorted(VALID))
def test_report_is_deterministic(family_id: str) -> None:
    inputs, design = VALID[family_id]
    first = calculate_from_inputs(family_id, inputs, _design(**design))
    second = calculate_from_inputs(family_id, inputs, _design(**design))
    assert first.report_sha256 == second.report_sha256
    assert first.canonical() == second.canonical()
    assert len(first.report_sha256) == 64


@pytest.mark.parametrize("family_id", sorted(VALID))
def test_tolerance_ranges_are_ordered(family_id: str) -> None:
    inputs, design = VALID[family_id]
    report = calculate_from_inputs(family_id, inputs, _design(**design))
    by_name: dict[str, dict[str, float]] = {}
    for result in report.results:
        if result.status == "OK":
            by_name.setdefault(result.name, {})[result.kind] = result.value  # type: ignore[assignment]
    ranged = {name: kinds for name, kinds in by_name.items() if {"MIN", "TYP", "MAX"} <= set(kinds)}
    if not ranged:
        # 电压跟随器与 MOSFET 的结构参数没有容差区间；仍要求报告可计算。
        assert report.status == "PASS"
        return
    for name, kinds in ranged.items():
        assert kinds["MIN"] <= kinds["TYP"] <= kinds["MAX"], (family_id, name, kinds)


def test_555_core_equations() -> None:
    inputs, _ = VALID["timing.astable_555"]
    report = calculate_from_inputs("timing.astable_555", inputs)
    values = {r.name: r.value for r in report.results if r.kind == "TYP" and r.status == "OK"}
    assert 0.95 <= values["555.frequency"] <= 1.05
    assert 60.0 <= values["555.duty_cycle"] <= 70.0
    assert values["555.t_high"] > values["555.t_low"]
    assert 0.008 <= values["555.led_current"] <= 0.012


def test_555_missing_frequency_is_needs_input() -> None:
    inputs = {
        "power.rails[0].voltage": 5.0,
        "io.outputs[0].type": "LED",
        "performance.output_current": 0.01,
    }
    report = calculate_from_inputs("timing.astable_555", inputs)
    assert report.status == "NEEDS_INPUT"
    assert "performance.frequency" in report.missing_inputs


def test_555_low_supply_is_unsupported() -> None:
    inputs = {
        "power.rails[0].voltage": 3.0,
        "performance.frequency": 1.0,
        "performance.duty_cycle": 66.7,
        "io.outputs[0].type": "LED",
        "performance.output_current": 0.01,
    }
    report = calculate_from_inputs("timing.astable_555", inputs)
    assert report.status == "UNSUPPORTED"
    assert any(c.check_id == "555.SUPPLY_RANGE" and c.status == "FAIL" for c in report.constraints)


def test_555_duty_at_or_below_50_is_unsupported() -> None:
    inputs = {
        "power.rails[0].voltage": 5.0,
        "performance.frequency": 1.0,
        "performance.duty_cycle": 40.0,
        "io.outputs[0].type": "LED",
        "performance.output_current": 0.01,
    }
    report = calculate_from_inputs("timing.astable_555", inputs)
    assert report.status == "UNSUPPORTED"


def test_ldo_missing_thermal_data_is_unknown() -> None:
    inputs, _ = VALID["power.ldo_linear"]
    report = calculate_from_inputs("power.ldo_linear", inputs)
    assert report.status == "UNKNOWN"
    assert "ldo.junction_temp" in report.unknowns
    assert any(c.check_id == "LDO.TJ_LIMIT" and c.status == "UNKNOWN" for c in report.constraints)


def test_ldo_vin_below_vout_is_unsupported() -> None:
    inputs = {
        "power.input.voltage_range": {"min": 3.0, "max": 3.6},
        "power.output.voltage": 3.3,
        "power.output.current": 0.5,
    }
    report = calculate_from_inputs("power.ldo_linear", inputs)
    assert report.status == "UNSUPPORTED"
    assert any(c.check_id == "LDO.HEADROOM" and c.status == "FAIL" for c in report.constraints)


def test_buck_step_down_violation() -> None:
    inputs = {
        "power.input.voltage_range": {"min": 3.0, "max": 3.6},
        "power.output.voltage": 3.3,
        "power.output.current": 0.5,
    }
    report = calculate_from_inputs("power.buck_basic", inputs)
    assert report.status == "UNSUPPORTED"


def test_buck_design_values_are_positive() -> None:
    inputs, _ = VALID["power.buck_basic"]
    report = calculate_from_inputs("power.buck_basic", inputs)
    values = {r.name: r.value for r in report.results if r.kind == "TYP" and r.status == "OK"}
    assert values["buck.inductance"] > 0
    assert values["buck.output_capacitance"] > 0
    assert values["buck.peak_current"] > values["buck.valley_current"]
    assert 0 < values["buck.duty_max"] < 0.95


def test_rc_missing_cutoff_is_needs_input() -> None:
    inputs = {
        "io.inputs[0].source_impedance": 1000.0,
        "io.outputs[0].load": 100000.0,
    }
    report = calculate_from_inputs("analog.lowpass_rc", inputs)
    assert report.status == "NEEDS_INPUT"
    assert "performance.cutoff_frequency" in report.missing_inputs


def test_rc_impossible_impedance_is_unsupported() -> None:
    inputs = {
        "performance.cutoff_frequency": 1000.0,
        "io.inputs[0].source_impedance": 10000.0,
        "io.outputs[0].load": 50000.0,
    }
    report = calculate_from_inputs("analog.lowpass_rc", inputs)
    assert report.status == "UNSUPPORTED"


def test_rc_loaded_cutoff_is_reported() -> None:
    inputs, _ = VALID["analog.lowpass_rc"]
    report = calculate_from_inputs("analog.lowpass_rc", inputs)
    values = {r.name: r.value for r in report.results if r.kind == "TYP" and r.status == "OK"}
    assert values["rc.loaded_cutoff"] >= values["rc.cutoff"]
    assert 0 < values["rc.dc_gain"] < 1
    assert values["rc.time_constant"] > 0


def test_comparator_out_of_rail_is_unsupported() -> None:
    inputs = {
        "power.rails[0].voltage": 5.0,
        "performance.threshold_voltage": 6.0,
    }
    report = calculate_from_inputs("analog.comparator_threshold", inputs)
    assert report.status == "UNSUPPORTED"


def test_mosfet_without_device_data_is_unknown() -> None:
    inputs, _ = VALID["switch.mosfet_low_side"]
    report = calculate_from_inputs("switch.mosfet_low_side", inputs)
    assert report.status == "UNKNOWN"
    assert "mos.conduction_loss" in report.unknowns
    assert "mos.vgs_margin" in report.unknowns


def test_mosfet_device_data_propagates() -> None:
    inputs, design = VALID["switch.mosfet_low_side"]
    report = calculate_from_inputs("switch.mosfet_low_side", inputs, _design(**design))
    values = {r.name: r.value for r in report.results if r.kind == "TYP" and r.status == "OK"}
    assert values["mos.conduction_loss"] == pytest.approx(0.5 * 0.5 * 0.028)
    assert values["mos.vgs_margin"] == pytest.approx(3.3 - 1.45)


def test_opamp_gain_and_output_range() -> None:
    inputs, _ = VALID["analog.opamp_non_inverting"]
    report = calculate_from_inputs("analog.opamp_non_inverting", inputs)
    values = {r.name: r.value for r in report.results if r.kind == "TYP" and r.status == "OK"}
    assert 9.5 <= values["nin.v.gain"] <= 10.5
    assert values["nin.v.vout_max"] <= 5.0
    assert values["nin.v.gbw_required"] >= 100000.0


def test_unknown_family_is_unsupported() -> None:
    report = calculate_from_inputs("m5.not_registered", {})
    assert report.status == "UNSUPPORTED"
    assert any(c.check_id == "ENGINE.FAMILY_SUPPORTED" for c in report.constraints)


def test_design_inputs_are_recorded() -> None:
    inputs, design = VALID["power.ldo_linear"]
    report = calculate_from_inputs("power.ldo_linear", inputs, _design(**design))
    assert report.design_inputs["ldo.dropout_max"] == pytest.approx(1.3)
    assert any("datasheet" in item for item in report.assumptions)


def test_e12_helper_is_deterministic() -> None:
    assert e12_nearest(4321.0) == 4700.0
    assert e12_nearest(4321.0) == e12_nearest(4321.0)


def test_calculate_from_topology_ir_555() -> None:
    case = next(case for case in FIXED_CASES if case["id"] == "R1")
    ir = parse_ir(case["text"])
    candidate_set = generate_from_requirement_ir(ir)
    candidate = next(c for c in candidate_set.candidates if c.family_id == "timing.astable_555")
    assert candidate.status == "SUPPORTED"
    report = calculate(candidate.topology_ir)
    assert report.family_id == "timing.astable_555"
    assert report.topology_sha256 == candidate.topology_ir.sha256()
    assert report.status == "PASS"
    values = {r.name: r.value for r in report.results if r.kind == "TYP" and r.status == "OK"}
    assert 0.9 <= values["555.frequency"] <= 1.1
    assert 0.005 <= values["555.led_current"] <= 0.015


def test_calculate_rejects_needs_input_topology() -> None:
    ir = parse_ir("设计一个 555 无稳态多谐振荡器，驱动一颗红色 LED 以约 1Hz 闪烁。")
    candidate_set = generate_from_requirement_ir(ir)
    candidate = next(c for c in candidate_set.candidates if c.family_id == "timing.astable_555")
    assert candidate.status == "NEEDS_INPUT"
    report = calculate(candidate.topology_ir)
    assert report.status == "NEEDS_INPUT"
    assert report.missing_inputs
