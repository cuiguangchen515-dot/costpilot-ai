"""M4.2 Topology IR 专项验收测试（协议 r2）。

覆盖：六类 / 九拓扑族、候选生成、状态语义、确定性序列化/回放、
缺失信息不补默认值、不支持不误判、参数类型与越界负向、结构不变量、
Topology IR → NetlistPlan 契约（555 真实引脚 + 其余族合成引脚边界）。
不执行真实 EDA，不修改 M4.1/M3.x 冻结测试。
"""
from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from app.planning.netlist import TOPOLOGY_555
from app.requirement_ir import FIXED_CASES, parse_ir
from app.topology_ir import (
    CATEGORIES,
    FAMILIES,
    NE555_REAL_PIN_BINDING,
    ModuleBinding,
    dump_candidate_set,
    dump_topology_ir,
    generate_from_requirement_ir,
    generate_from_structured,
    load_candidate_set,
    load_topology_ir,
    missing_names,
    parse_missing_name,
    structured_param_dict,
    to_netlist_plan,
)
from app.topology_ir.schema import CandidateSet, TopologyIR

FIXED = {case["id"]: parse_ir(case["text"]) for case in FIXED_CASES}
R1_IR = FIXED["R1"]


def _candidate(candidate_set, family_id: str):
    for candidate in candidate_set.candidates:
        if candidate.family_id == family_id:
            return candidate
    raise AssertionError(f"candidate {family_id} not found; got {[c.family_id for c in candidate_set.candidates]}")


def _structured(function: str, params: dict[str, dict]) -> object:
    return generate_from_structured(structured_param_dict(function, params))


# ---------------------------------------------------------------- 九族参数矩阵
ASTABLE_VALID = {
    "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
    "performance.frequency": {"value": 1.0, "unit": "Hz"},
    "io.outputs[0].type": {"value": "LED"},
    "performance.output_current": {"value": 0.01, "unit": "A"},
}
POWER_VALID = {
    "power.input.voltage_range": {"value": {"min": 4.75, "max": 5.25}, "unit": "V"},
    "power.output.voltage": {"value": 3.3, "unit": "V"},
    "power.output.current": {"value": 0.5, "unit": "A"},
}
AMP_VALID = {
    "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
    "performance.gain": {"value": 10.0},
    "io.inputs[0].range": {"value": {"min": 0.1, "max": 0.4}, "unit": "V"},
    "io.outputs[0].load": {"value": 10000.0, "unit": "ohm"},
}
BUFFER_VALID = {
    "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
    "io.inputs[0].range": {"value": {"min": 0.5, "max": 3.5}, "unit": "V"},
    "io.outputs[0].load": {"value": 10000.0, "unit": "ohm"},
    "performance.bandwidth": {"value": 1000000.0, "unit": "Hz"},
}
LOWPASS_VALID = {
    "performance.cutoff_frequency": {"value": 1000.0, "unit": "Hz"},
    "io.inputs[0].source_impedance": {"value": 1000.0, "unit": "ohm"},
    "io.outputs[0].load": {"value": 100000.0, "unit": "ohm"},
}
COMPARATOR_VALID = {
    "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
    "performance.threshold_voltage": {"value": 2.5, "unit": "V"},
    "io.inputs[0].signal_type": {"value": "analog"},
}
MOSFET_VALID = {
    "power.rails[0].voltage": {"value": 12.0, "unit": "V"},
    "performance.output_current": {"value": 0.5, "unit": "A"},
    "control.logic_voltage": {"value": 3.3, "unit": "V"},
    "io.outputs[0].type": {"value": "resistive_load"},
}

# family -> (function, 合法参数, 缺失键, 越界参数)
FAMILY_MATRIX = {
    "timing.astable_555": (
        "oscillate_astable",
        ASTABLE_VALID,
        "performance.frequency",
        {**ASTABLE_VALID, "power.rails[0].voltage": {"value": 3.0, "unit": "V"}},
    ),
    "timing.astable_multivibrator": (
        "oscillate_astable",
        ASTABLE_VALID,
        "performance.frequency",
        {**ASTABLE_VALID, "power.rails[0].voltage": {"value": 20.0, "unit": "V"}},
    ),
    "power.ldo_linear": (
        "voltage_regulation",
        POWER_VALID,
        "power.input.voltage_range",
        {**POWER_VALID, "power.input.voltage_range": {"value": {"min": 3.0, "max": 3.3}, "unit": "V"}},
    ),
    "power.buck_basic": (
        "voltage_regulation",
        POWER_VALID,
        "power.input.voltage_range",
        {**POWER_VALID, "power.input.voltage_range": {"value": {"min": 3.0, "max": 3.3}, "unit": "V"}},
    ),
    "analog.opamp_non_inverting": (
        "amplification",
        AMP_VALID,
        "performance.gain",
        {**AMP_VALID, "performance.gain": {"value": 0.5}},
    ),
    "analog.opamp_buffer": (
        "voltage_buffer",
        BUFFER_VALID,
        "performance.bandwidth",
        {**BUFFER_VALID, "performance.gain": {"value": 2.0}},
    ),
    "analog.lowpass_rc": (
        "low_pass_filter",
        LOWPASS_VALID,
        "io.outputs[0].load",
        {**LOWPASS_VALID, "performance.cutoff_frequency": {"value": 0.0, "unit": "Hz"}},
    ),
    "analog.comparator_threshold": (
        "threshold_detection",
        COMPARATOR_VALID,
        "performance.threshold_voltage",
        {**COMPARATOR_VALID, "performance.threshold_voltage": {"value": 5.5, "unit": "V"}},
    ),
    "switch.mosfet_low_side": (
        "low_side_switch",
        MOSFET_VALID,
        "control.logic_voltage",
        {**MOSFET_VALID, "control.logic_voltage": {"value": 0.0, "unit": "V"}},
    ),
}


def _all_non_unsupported_topologies() -> list[tuple[str, TopologyIR]]:
    rows: list[tuple[str, TopologyIR]] = []
    for case_id in ("R1", "R2", "R3", "R4", "R6", "R9"):
        candidate_set = generate_from_requirement_ir(FIXED[case_id])
        for candidate in candidate_set.candidates:
            if candidate.topology_ir is not None:
                rows.append((f"{case_id}:{candidate.family_id}", candidate.topology_ir))
    for family_id, (function, params, _missing, _invalid) in FAMILY_MATRIX.items():
        candidate = _candidate(_structured(function, params), family_id)
        if candidate.topology_ir is not None:
            rows.append((f"matrix:{family_id}", candidate.topology_ir))
    return rows


# ---------------------------------------------------------------- 拓扑库
def test_registry_covers_six_categories_nine_families_with_rules() -> None:
    assert set(CATEGORIES) == {
        "timing_oscillation",
        "power_conversion",
        "signal_amplification",
        "signal_filtering",
        "comparison_detection",
        "switch_control",
    }
    assert len(FAMILIES) == 9
    assert set(FAMILY_MATRIX) == set(FAMILIES)
    covered = {spec.category for spec in FAMILIES.values()}
    assert covered == set(CATEGORIES)
    for spec in FAMILIES.values():
        assert spec.version
        assert spec.validation_rules
        assert spec.unsupported_conditions
        assert spec.required
        assert callable(spec.build) and callable(spec.check)


def test_lowpass_is_filtering_not_amplification() -> None:
    assert FAMILIES["analog.lowpass_rc"].category == "signal_filtering"
    assert FAMILIES["analog.opamp_non_inverting"].category == "signal_amplification"


# ---------------------------------------------------------------- 候选生成
def test_astable_requirement_generates_two_supported_candidates() -> None:
    candidate_set = generate_from_requirement_ir(R1_IR)
    assert candidate_set.overall_status == "SUPPORTED"
    ids = [c.family_id for c in candidate_set.candidates]
    assert ids == ["timing.astable_555", "timing.astable_multivibrator"]
    assert all(c.status == "SUPPORTED" for c in candidate_set.candidates)


def test_candidate_order_and_serialization_are_deterministic() -> None:
    first = generate_from_requirement_ir(R1_IR)
    for _ in range(20):
        again = generate_from_requirement_ir(R1_IR)
        assert again.sha256() == first.sha256()
        assert dump_candidate_set(again) == dump_candidate_set(first)
    ids = [c.family_id for c in first.candidates]
    assert ids == sorted(ids)


def test_candidate_set_roundtrip_preserves_bytes() -> None:
    candidate_set = generate_from_requirement_ir(R1_IR)
    text = dump_candidate_set(candidate_set)
    restored = load_candidate_set(text)
    assert restored.sha256() == candidate_set.sha256()
    assert dump_candidate_set(restored) == text
    topology_text = dump_topology_ir(candidate_set.candidates[0].topology_ir)
    assert load_topology_ir(topology_text).sha256() == candidate_set.candidates[0].topology_ir.sha256()


def test_missing_frequency_is_not_silently_defaulted() -> None:
    candidate_set = _structured(
        "oscillate_astable",
        {
            "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
            "io.outputs[0].type": {"value": "LED"},
            "performance.output_current": {"value": 0.01, "unit": "A"},
        },
    )
    assert candidate_set.overall_status == "NEEDS_INPUT"
    for candidate in candidate_set.candidates:
        assert candidate.status == "NEEDS_INPUT"
        assert "performance.frequency" in missing_names(candidate)
        assert "derived.timing.period_s" not in candidate.topology_ir.parameters


def test_power_requirement_yields_two_needs_input_candidates() -> None:
    candidate_set = generate_from_requirement_ir(FIXED["R4"])
    assert candidate_set.overall_status == "NEEDS_INPUT"
    assert [c.family_id for c in candidate_set.candidates] == [
        "power.buck_basic",
        "power.ldo_linear",
    ]
    for candidate in candidate_set.candidates:
        assert candidate.status == "NEEDS_INPUT"
        assert missing_names(candidate) == ["power.input.voltage_range"]


def test_structured_power_candidates_supported_with_derived_parameters() -> None:
    candidate_set = _structured(
        "voltage_regulation",
        {
            "power.input.voltage_range": {
                "value": {"min": 4.75, "max": 5.25},
                "unit": "V",
                "evidence_ref": "spec:input-range",
            },
            "power.output.voltage": {"value": 3.3, "unit": "V", "evidence_ref": "spec:vout"},
            "power.output.current": {"value": 1.0, "unit": "A", "evidence_ref": "spec:iout"},
        },
    )
    assert candidate_set.overall_status == "SUPPORTED"
    ldo = _candidate(candidate_set, "power.ldo_linear")
    buck = _candidate(candidate_set, "power.buck_basic")
    assert ldo.topology_ir.parameters["derived.power.dissipation_w"].value == pytest.approx(1.95)
    assert ldo.topology_ir.parameters["derived.power.efficiency_est"].value == pytest.approx(3.3 / 5.25)
    assert buck.topology_ir.parameters["derived.power.duty_cycle_ideal"].value == pytest.approx(3.3 / 4.75)


def test_ldo_and_buck_unsupported_when_input_not_above_output() -> None:
    candidate_set = _structured(
        "voltage_regulation",
        {
            "power.input.voltage_range": {
                "value": {"min": 3.0, "max": 3.3},
                "unit": "V",
                "evidence_ref": "spec:input-range",
            },
            "power.output.voltage": {"value": 3.3, "unit": "V", "evidence_ref": "spec:vout"},
            "power.output.current": {"value": 0.5, "unit": "A", "evidence_ref": "spec:iout"},
        },
    )
    assert candidate_set.overall_status == "UNSUPPORTED"
    for candidate in candidate_set.candidates:
        assert candidate.status == "UNSUPPORTED"
        assert candidate.topology_ir is None
        assert any("Vin(min)" in reason for reason in candidate.reasons)


# ---------------------------------------------------------------- 放大/比较/开关
def test_opamp_non_inverting_derives_feedback_ratio() -> None:
    candidate_set = _structured(
        "amplification",
        {
            "power.rails[0].voltage": {"value": 5.0, "unit": "V", "evidence_ref": "spec:vcc"},
            "performance.gain": {"value": 10.0, "evidence_ref": "spec:gain"},
            "io.inputs[0].range": {
                "value": {"min": 0.1, "max": 0.4},
                "unit": "V",
                "evidence_ref": "spec:vin",
            },
            "io.outputs[0].load": {"value": 10000.0, "unit": "ohm", "evidence_ref": "spec:load"},
        },
    )
    candidate = _candidate(candidate_set, "analog.opamp_non_inverting")
    assert candidate.status == "SUPPORTED"
    ratio = candidate.topology_ir.parameters["derived.analog.feedback_ratio"]
    assert ratio.value == pytest.approx(9.0)
    assert ratio.rule_id == "RULE_NONINVERTING_FEEDBACK_RATIO"


def test_opamp_gain_below_one_is_unsupported() -> None:
    candidate_set = _structured(
        "amplification",
        {
            "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
            "performance.gain": {"value": 0.5},
            "io.inputs[0].range": {"value": {"min": 0.1, "max": 0.4}, "unit": "V"},
            "io.outputs[0].load": {"value": 10000.0, "unit": "ohm"},
        },
    )
    candidate = _candidate(candidate_set, "analog.opamp_non_inverting")
    assert candidate.status == "UNSUPPORTED"
    assert any("gain >= 1" in reason for reason in candidate.reasons)


def test_buffer_requirement_maps_to_buffer_family() -> None:
    candidate_set = generate_from_requirement_ir(FIXED["R2"])
    assert [c.family_id for c in candidate_set.candidates] == ["analog.opamp_buffer"]
    candidate = candidate_set.candidates[0]
    assert candidate.status == "SUPPORTED"
    assert any(net.net_id == "VOUT" for net in candidate.topology_ir.connections)


def test_comparator_threshold_supported_and_out_of_rail_unsupported() -> None:
    ok = _structured(
        "threshold_detection",
        {
            "power.rails[0].voltage": {"value": 5.0, "unit": "V", "evidence_ref": "spec:vcc"},
            "performance.threshold_voltage": {"value": 2.5, "unit": "V", "evidence_ref": "spec:vth"},
            "io.inputs[0].signal_type": {"value": "analog", "evidence_ref": "spec:signal"},
        },
    )
    candidate = _candidate(ok, "analog.comparator_threshold")
    assert candidate.status == "SUPPORTED"
    assert candidate.topology_ir.parameters["derived.analog.divider_ratio"].value == pytest.approx(0.5)

    bad = _structured(
        "threshold_detection",
        {
            "power.rails[0].voltage": {"value": 5.0, "unit": "V"},
            "performance.threshold_voltage": {"value": 5.5, "unit": "V"},
            "io.inputs[0].signal_type": {"value": "analog"},
        },
    )
    assert _candidate(bad, "analog.comparator_threshold").status == "UNSUPPORTED"


def test_mosfet_low_side_keeps_gate_margin_unknown() -> None:
    candidate_set = _structured(
        "low_side_switch",
        {
            "power.rails[0].voltage": {"value": 12.0, "unit": "V", "evidence_ref": "spec:vload"},
            "performance.output_current": {"value": 0.5, "unit": "A", "evidence_ref": "spec:iload"},
            "control.logic_voltage": {"value": 3.3, "unit": "V", "evidence_ref": "spec:3v3"},
            "io.outputs[0].type": {"value": "resistive_load", "evidence_ref": "spec:load"},
        },
    )
    candidate = _candidate(candidate_set, "switch.mosfet_low_side")
    assert candidate.status == "SUPPORTED"
    margin = candidate.topology_ir.parameters["derived.switch.vgs_margin"]
    assert margin.status == "UNKNOWN" and margin.value is None
    assert "datasheet" in margin.note


def test_mosfet_missing_logic_voltage_is_needs_input() -> None:
    candidate_set = _structured(
        "low_side_switch",
        {
            "power.rails[0].voltage": {"value": 12.0, "unit": "V"},
            "performance.output_current": {"value": 0.5, "unit": "A"},
            "io.outputs[0].type": {"value": "resistive_load"},
        },
    )
    candidate = _candidate(candidate_set, "switch.mosfet_low_side")
    assert candidate.status == "NEEDS_INPUT"
    assert "control.logic_voltage" in missing_names(candidate)


def test_lowpass_requirement_keeps_missing_loading_parameters() -> None:
    candidate_set = generate_from_requirement_ir(FIXED["R3"])
    candidate = _candidate(candidate_set, "analog.lowpass_rc")
    assert candidate.status == "NEEDS_INPUT"
    assert missing_names(candidate) == [
        "io.inputs[0].source_impedance",
        "io.outputs[0].load",
    ]


# ---------------------------------------------------------------- 不支持语义
def test_unmatched_requirement_has_no_candidates() -> None:
    candidate_set = generate_from_requirement_ir(FIXED["R10"])
    assert candidate_set.overall_status == "UNSUPPORTED"
    assert candidate_set.candidates == []
    assert any("未覆盖功能" in note for note in candidate_set.notes)


def test_led_constant_current_is_out_of_m4_2_scope() -> None:
    candidate_set = generate_from_requirement_ir(FIXED["R5"])
    assert candidate_set.overall_status == "UNSUPPORTED"
    assert candidate_set.candidates == []


def test_m41_unsupported_comparator_becomes_needs_input_candidates() -> None:
    candidate_set = generate_from_requirement_ir(FIXED["R9"])
    assert candidate_set.function == "threshold_detection"
    assert candidate_set.overall_status == "NEEDS_INPUT"
    assert _candidate(candidate_set, "analog.comparator_threshold").status == "NEEDS_INPUT"


def test_requirement_ir_is_not_mutated() -> None:
    before = R1_IR.sha256()
    snapshot = copy.deepcopy(R1_IR.to_dict())
    generate_from_requirement_ir(R1_IR)
    assert R1_IR.sha256() == before
    assert R1_IR.to_dict() == snapshot


def test_one_of_missing_name_expands() -> None:
    assert parse_missing_name("one_of:a.b|c.d") == ["a.b", "c.d"]
    assert parse_missing_name("performance.frequency") == ["performance.frequency"]


# ---------------------------------------------------------------- NetlistPlan 转换
def test_netlist_conversion_with_real_ne555_pins_matches_m31_topology() -> None:
    candidate_set = generate_from_requirement_ir(R1_IR)
    candidate = _candidate(candidate_set, "timing.astable_555")
    result = to_netlist_plan(candidate.topology_ir, NE555_REAL_PIN_BINDING)
    assert result.status == "NETLIST_PLAN_READY"
    plan = result.netlist_plan
    assert plan is not None
    expected = {
        name: sorted(f"{refdes}.{pin}" for refdes, pin, _role in members)
        for name, _net_class, members, _rationale, _evidence in TOPOLOGY_555
    }
    actual = {net.name: sorted(p.pin for p in net.pins) for net in plan.nets}
    assert actual == expected
    assert plan.summary.component_count == 7
    assert plan.summary.net_count == 7


def test_netlist_conversion_requires_bindings() -> None:
    candidate = _candidate(generate_from_requirement_ir(R1_IR), "timing.astable_555")
    result = to_netlist_plan(candidate.topology_ir, [])
    assert result.status == "BINDING_REQUIRED"
    assert "module:U1" in result.unresolved


def test_netlist_conversion_rejects_unknown_module_binding() -> None:
    candidate = _candidate(generate_from_requirement_ir(R1_IR), "timing.astable_555")
    result = to_netlist_plan(
        candidate.topology_ir,
        [*NE555_REAL_PIN_BINDING, ModuleBinding(module_id="X9", refdes="X9", pin_map={"P1": "1"})],
    )
    assert result.status == "BLOCKED"


def test_netlist_conversion_blocked_for_needs_input_topology() -> None:
    candidate = generate_from_requirement_ir(FIXED["R4"]).candidates[0]
    result = to_netlist_plan(candidate.topology_ir, [])
    assert result.status == "BLOCKED"


# ---------------------------------------------------------------- Schema 负向
def test_topology_ir_rejects_extra_fields_and_inconsistent_status() -> None:
    topology = _candidate(generate_from_requirement_ir(R1_IR), "timing.astable_555").topology_ir
    payload = topology.to_dict()
    with pytest.raises(ValidationError):
        TopologyIR.model_validate({**payload, "unexpected": 1})
    broken = copy.deepcopy(payload)
    broken["missing"] = [{"name": "performance.frequency", "required_by": "parameter"}]
    with pytest.raises(ValidationError):
        TopologyIR.model_validate(broken)


def test_candidate_set_rejects_unsorted_or_duplicate_candidates() -> None:
    from app.topology_ir.schema import CandidateSet

    payload = generate_from_requirement_ir(R1_IR).to_dict()
    reversed_payload = copy.deepcopy(payload)
    reversed_payload["candidates"] = list(reversed(reversed_payload["candidates"]))
    with pytest.raises(ValidationError):
        CandidateSet.model_validate(reversed_payload)

    duplicated = copy.deepcopy(payload)
    duplicated["candidates"] = [duplicated["candidates"][0], duplicated["candidates"][0]]
    with pytest.raises(ValidationError):
        CandidateSet.model_validate(duplicated)


def test_structured_input_requires_evidence_reference() -> None:
    from app.topology_ir.schema import StructuredParam, StructuredRequirement

    with pytest.raises(ValidationError):
        StructuredRequirement(
            function="voltage_regulation",
            params={"power.output.voltage": StructuredParam(value=3.3, evidence_ref="")},
        )


# ---------------------------------------------------------------- 九族逐族矩阵
@pytest.mark.parametrize("family_id", sorted(FAMILY_MATRIX))
def test_family_positive_input_is_supported(family_id: str) -> None:
    function, params, _missing, _invalid = FAMILY_MATRIX[family_id]
    candidate = _candidate(_structured(function, params), family_id)
    assert candidate.status == "SUPPORTED"
    topology = candidate.topology_ir
    assert topology is not None and topology.status == "SUPPORTED"
    assert topology.ports and topology.modules and topology.connections
    assert topology.missing == []
    assert topology.unsupported_reason is None


@pytest.mark.parametrize("family_id", sorted(FAMILY_MATRIX))
def test_family_missing_required_parameter_is_needs_input(family_id: str) -> None:
    function, params, missing_key, _invalid = FAMILY_MATRIX[family_id]
    incomplete = {key: value for key, value in params.items() if key != missing_key}
    candidate = _candidate(_structured(function, incomplete), family_id)
    assert candidate.status == "NEEDS_INPUT"
    assert missing_key in missing_names(candidate)
    topology = candidate.topology_ir
    assert topology is not None and topology.status == "NEEDS_INPUT"
    assert topology.ports and topology.modules and topology.connections


@pytest.mark.parametrize("family_id", sorted(FAMILY_MATRIX))
def test_family_out_of_range_input_is_unsupported(family_id: str) -> None:
    function, _params, _missing, invalid = FAMILY_MATRIX[family_id]
    candidate = _candidate(_structured(function, invalid), family_id)
    assert candidate.status == "UNSUPPORTED"
    assert candidate.topology_ir is None
    assert candidate.reasons


def test_parameter_type_errors_are_unsupported_not_missing() -> None:
    wrong_type = {**ASTABLE_VALID, "performance.frequency": {"value": "1Hz"}}
    for family_id in ("timing.astable_555", "timing.astable_multivibrator"):
        candidate = _candidate(_structured("oscillate_astable", wrong_type), family_id)
        assert candidate.status == "UNSUPPORTED"
        assert any("必须是数值" in reason for reason in candidate.reasons)

    wrong_range = {**POWER_VALID, "power.input.voltage_range": {"value": "5V"}}
    for family_id in ("power.ldo_linear", "power.buck_basic"):
        candidate = _candidate(_structured("voltage_regulation", wrong_range), family_id)
        assert candidate.status == "UNSUPPORTED"
        assert any("必须是 {min,max}" in reason for reason in candidate.reasons)


# ---------------------------------------------------------------- 结构不变量
def test_all_generated_topologies_are_structurally_complete() -> None:
    rows = _all_non_unsupported_topologies()
    assert rows
    for label, topology in rows:
        assert topology.ports, f"{label}: no external ports"
        assert topology.modules and topology.connections, label
        module_ids = {module.module_id for module in topology.modules}
        pins_by_module = {module.module_id: {p.port_id for p in module.ports} for module in topology.modules}
        seen_pins: dict[tuple[str, str], str] = {}
        connected: set[str] = set()
        for net in topology.connections:
            assert net.members, f"{label}:{net.net_id}: empty net"
            for member in net.members:
                assert member.module_id in module_ids, f"{label}:{net.net_id}: unknown module"
                assert member.port_id in pins_by_module[member.module_id], f"{label}:{net.net_id}: unknown port"
                key = (member.module_id, member.port_id)
                assert key not in seen_pins, f"{label}: pin {key} in {seen_pins[key]} and {net.net_id}"
                seen_pins[key] = net.net_id
                connected.add(member.module_id)
        assert connected == module_ids, f"{label}: disconnected modules {sorted(module_ids - connected)}"


def test_multi_candidate_topologies_actually_differ() -> None:
    astable = generate_from_requirement_ir(R1_IR)
    first, second = astable.candidates
    first_modules = {m.module_id for m in first.topology_ir.modules}
    second_modules = {m.module_id for m in second.topology_ir.modules}
    first_nets = {n.net_id for n in first.topology_ir.connections}
    second_nets = {n.net_id for n in second.topology_ir.connections}
    assert first_modules != second_modules
    assert first_nets != second_nets

    power = generate_from_requirement_ir(FIXED["R4"])
    ldo = _candidate(power, "power.ldo_linear").topology_ir
    buck = _candidate(power, "power.buck_basic").topology_ir
    assert {m.module_id for m in ldo.modules} != {m.module_id for m in buck.modules}


def test_topology_sha_covers_full_normalized_payload() -> None:
    topology = _candidate(generate_from_requirement_ir(R1_IR), "timing.astable_555").topology_ir
    payload = topology.to_dict()
    baseline = topology.sha256()
    mutated = copy.deepcopy(payload)
    mutated["limitations"] = [*mutated["limitations"], "sha-sensitivity-probe"]
    assert TopologyIR.model_validate(mutated).sha256() != baseline
    mutated_param = copy.deepcopy(payload)
    first_parameter = sorted(mutated_param["parameters"])[0]
    mutated_param["parameters"][first_parameter]["note"] = "sha-sensitivity-probe"
    assert TopologyIR.model_validate(mutated_param).sha256() != baseline
    assert len(baseline) == 64


# ---------------------------------------------------------------- 全族转换边界
def _synthetic_bindings(topology: TopologyIR) -> list[ModuleBinding]:
    """仅验证转换契约的合成引脚；不代表任何真实器件或库引脚。"""
    return [
        ModuleBinding(
            module_id=module.module_id,
            refdes=module.module_id,
            pin_map={port.port_id: str(index + 1) for index, port in enumerate(module.ports)},
        )
        for module in topology.modules
    ]


@pytest.mark.parametrize("family_id", sorted(FAMILY_MATRIX))
def test_all_families_netlist_conversion_boundary(family_id: str) -> None:
    function, params, _missing, _invalid = FAMILY_MATRIX[family_id]
    candidate = _candidate(_structured(function, params), family_id)
    assert candidate.status == "SUPPORTED"
    topology = candidate.topology_ir

    blocked = to_netlist_plan(topology, [])
    assert blocked.status == "BINDING_REQUIRED"
    assert blocked.unresolved

    result = to_netlist_plan(topology, _synthetic_bindings(topology))
    assert result.status == "NETLIST_PLAN_READY"
    plan = result.netlist_plan
    assert plan is not None
    assert plan.summary.component_count == len(topology.modules)
    assert plan.summary.net_count == len(topology.connections)
    assert plan.summary.pin_count == sum(len(net.members) for net in topology.connections)
    assert {net.name for net in plan.nets} == {net.net_id for net in topology.connections}


# ---------------------------------------------------------------- Schema 结构负向
def test_topology_ir_requires_ports_for_supported_and_needs_input() -> None:
    supported = _candidate(generate_from_requirement_ir(R1_IR), "timing.astable_555").topology_ir
    payload = supported.to_dict()
    broken = {**payload, "ports": []}
    with pytest.raises(ValidationError):
        TopologyIR.model_validate(broken)

    needs_input = _candidate(generate_from_requirement_ir(FIXED["R3"]), "analog.lowpass_rc").topology_ir
    broken_needs = {**needs_input.to_dict(), "ports": []}
    with pytest.raises(ValidationError):
        TopologyIR.model_validate(broken_needs)


def test_topology_ir_rejects_orphan_module_and_pin_in_two_nets() -> None:
    topology = _candidate(generate_from_requirement_ir(R1_IR), "timing.astable_555").topology_ir
    payload = topology.to_dict()

    reused_pin = copy.deepcopy(payload)
    reused_pin["connections"].append(
        {
            "net_id": "N_EXTRA",
            "net_class": "signal",
            "members": [{"module_id": "R1", "port_id": "P1"}],
            "note": "",
        }
    )
    with pytest.raises(ValidationError):
        TopologyIR.model_validate(reused_pin)

    orphan = copy.deepcopy(payload)
    orphan["connections"] = [net for net in orphan["connections"] if net["net_id"] not in ("N_OUT", "N_LED")]
    with pytest.raises(ValidationError):
        TopologyIR.model_validate(orphan)
