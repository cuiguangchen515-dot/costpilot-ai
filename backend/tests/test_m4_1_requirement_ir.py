"""M4.1 Requirement IR v2 验收测试。

覆盖 R1–R10、路径 lint、合法组合、RANGE、Evidence、确定性、
扩展集、34 条 Held-out、v1 Adapter 与器件参数模型。
不生成 NetlistPlan、不选型、不执行 EDA。
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.requirement_ir import (
    FIXED_CASES,
    R8_TEMPLATE,
    R8_VARIANTS,
    TOPOLOGY_FAMILIES,
    DeviceParameter,
    DeviceParameterModel,
    DeviceSource,
    adapt_v1_requirement,
    canonical_json,
    evidence_coverage,
    held_out_metrics,
    lint_path,
    parse_ir,
    required_field_metrics,
    status_metrics,
)
from app.requirement_ir.metrics import (
    combine_metrics,
    determinism_metric,
    missing_recall,
    unsupported_false_accept,
)
from app.requirement_ir.regressions import EXPANDED_CASES, HELD_OUT_CASES
from app.requirement_ir.schema import FieldValue

ROOT = Path(__file__).resolve().parents[2]
M3_4_MANIFEST = Path(__file__).parent / "fixtures" / "m3_4.json"


@pytest.fixture(scope="module")
def fixed_irs():
    return {case["id"]: parse_ir(case["text"]) for case in FIXED_CASES}


def _expanded_irs():
    return [{**case, "ir": parse_ir(case["text"])} for case in EXPANDED_CASES]


def _held_out_irs():
    return [{**case, "ir": parse_ir(case["text"])} for case in HELD_OUT_CASES]


# ------------------------------------------------------------------ R1–R10
def test_fixed_cases_match_frozen_expectations(fixed_irs) -> None:
    for case in FIXED_CASES:
        ir = fixed_irs[case["id"]]
        assert ir.topology.family == case["family"], case["id"]
        assert ir.status.classification_status == case["classification"], case["id"]
        assert ir.status.parameter_status == case["parameter"], case["id"]
        assert ir.status.overall_status == case["overall"], case["id"]
        assert [item.path for item in ir.missing] == case["missing"], case["id"]


def test_r8_voltage_variants_normalize_identically() -> None:
    values = []
    spans = []
    for variant in R8_VARIANTS:
        ir = parse_ir(R8_TEMPLATE.format(voltage=variant))
        field = ir.design_requirements["power.rails[0].voltage"]
        values.append(field.value)
        evidence = next(e for e in ir.evidence if e.evidence_id in field.evidence_ids)
        text = R8_TEMPLATE.format(voltage=variant)
        spans.append(text[evidence.span[0] : evidence.span[1]])
    assert values == [5.0, 5.0, 5.0, 5.0]
    assert spans == ["5V", "5 V", "5伏", "5.0V"]


def test_r2_derived_and_assumed_fields(fixed_irs) -> None:
    ir = fixed_irs["R2"]
    output_range = ir.design_requirements["io.outputs[0].range"]
    assert output_range.value_status == "DERIVED"
    assert output_range.derivation_rule_id == "unity_gain_output_range"
    assert ir.design_requirements["performance.gain_tolerance"].value_status == "ASSUMED"
    assert ir.design_requirements["constraints.temperature_c"].value_status == "ASSUMED"
    assert ir.status.selection_status == "NOT_STARTED"
    assert ir.derived_device_constraints["analog.buffer_unity"]["selection_status"] == "NOT_STARTED"


def test_r4_r7_candidates_and_efficiency_not_blocking(fixed_irs) -> None:
    for case_id in ("R4", "R7"):
        ir = fixed_irs[case_id]
        assert ir.topology.family is None
        families = {candidate.family for candidate in ir.topology.candidates}
        assert families == {"power.ldo_linear", "power.buck_switching"}
        missing = {item.path for item in ir.missing}
        assert "power.efficiency_priority" not in missing
        assert missing == {
            "power.input.voltage_range",
            "constraints.ambient_temperature_c",
            "constraints.topology_preference",
        }
        assert ir.status.overall_status == "NEEDS_INPUT"


def test_r5_does_not_select_resistor_or_driver(fixed_irs) -> None:
    ir = fixed_irs["R5"]
    assert ir.topology.family == "led.constant_current"
    assert ir.status.overall_status == "NEEDS_INPUT"
    assert set(ir.design_requirements) == {
        "performance.output_current",
        "io.outputs[0].type",
        "power.rails[0].voltage",
        "power.current_capability",
        "io.outputs[0].led_forward_voltage",
        "io.outputs[0].string_config",
    }
    assert ir.derived_device_constraints == {}
    assert "resistor" not in canonical_json(ir.to_dict())


def test_r6_topology_unknown_and_missing_split(fixed_irs) -> None:
    ir = fixed_irs["R6"]
    assert ir.topology.family is None
    assert ir.topology.family != "timing.astable_555"
    assert ir.topology.classification_status == "NEEDS_INPUT"
    assert ir.topology.topology_confirmation_required is True
    levels = {item.path: item.level for item in ir.missing}
    assert levels["topology.family"] == "topology_choice"
    assert levels["power.rails[0].voltage"] == "planning_required"
    assert levels["performance.frequency"] == "planning_required"
    assert levels["io.outputs[0].type"] == "planning_required"
    assert "timing.astable_555" not in canonical_json(ir.to_dict()["design_requirements"])


def test_r9_opamp_does_not_enter_formal_fields(fixed_irs) -> None:
    ir = fixed_irs["R9"]
    assert ir.status.overall_status == "UNSUPPORTED"
    assert ir.unsupported and ir.unsupported.candidate_family == "analog.comparator"
    assert ir.design_requirements == {}
    joined = canonical_json(ir.to_dict())
    assert "analog.buffer_unity" not in joined
    assert "运放" not in canonical_json(ir.design_requirements)


def test_r10_no_matching_topology(fixed_irs) -> None:
    ir = fixed_irs["R10"]
    assert ir.status.overall_status == "UNSUPPORTED"
    assert ir.unsupported and ir.unsupported.reason == "NO_MATCHING_TOPOLOGY"


# --------------------------------------------------------------- 路径 lint
def test_all_fixed_paths_lint_and_abbreviations_rejected(fixed_irs) -> None:
    for ir in fixed_irs.values():
        for path in ir.design_requirements:
            lint_path(path)
        for item in ir.missing:
            lint_path(item.path, allow_meta=True)
    for bad in ("supply.voltage", "current_capability", "led_forward_voltage", "string_config"):
        with pytest.raises(ValueError):
            lint_path(bad)


def test_path_lint_rejects_abbreviation_inside_ir() -> None:
    ir = parse_ir(FIXED_CASES[0]["text"]).to_dict()
    ir["design_requirements"]["supply.voltage"] = ir["design_requirements"].pop(
        "power.rails[0].voltage"
    )
    ir["design_requirements"]["supply.voltage"]["path"] = "supply.voltage"
    from app.requirement_ir.schema import RequirementIR

    with pytest.raises(ValidationError):
        RequirementIR(**ir)


# ------------------------------------------------------ 合法组合 / RANGE
def test_value_status_source_matrix_rejects_illegal_combinations() -> None:
    with pytest.raises(ValidationError):
        FieldValue(
            path="power.rails[0].voltage",
            value=5.0,
            value_status="EXPLICIT",
            source_type="CATALOG",
        )
    with pytest.raises(ValidationError):
        FieldValue(
            path="power.rails[0].voltage",
            value=5.0,
            value_status="ASSUMED",
            source_type="USER_TEXT",
        )
    with pytest.raises(ValidationError):
        FieldValue(
            path="power.rails[0].voltage",
            value=5.0,
            value_status="EXPLICIT",
            source_type="USER_TEXT",
            evidence_ids=[],
        )
    with pytest.raises(ValidationError):
        FieldValue(
            path="power.rails[0].voltage",
            value=5.0,
            value_status="DERIVED",
            source_type="DERIVED",
        )
    with pytest.raises(ValidationError):
        FieldValue(
            path="performance.cutoff_frequency",
            value=1000.0,
            value_status="NOT_APPLICABLE",
            source_type="RULE",
            unknown_reason="NOT_PROVIDED",
        )
    with pytest.raises(ValidationError):
        FieldValue(
            path="io.inputs[0].range",
            value=[0.5, 3.5],
            value_status="EXPLICIT",
            source_type="USER_TEXT",
            operator="RANGE",
            evidence_ids=["ev-1"],
        )
    with pytest.raises(ValidationError):
        FieldValue(
            path="io.inputs[0].range",
            value={"min": 4.0, "max": 3.0},
            value_status="EXPLICIT",
            source_type="USER_TEXT",
            operator="RANGE",
            evidence_ids=["ev-1"],
        )


def test_range_is_object_with_min_max(fixed_irs) -> None:
    field = fixed_irs["R2"].design_requirements["io.inputs[0].range"]
    assert field.operator == "RANGE"
    assert field.value == {"min": 0.5, "max": 3.5}


# ------------------------------------------------------------- Evidence
def test_span_basis_and_utf8_byte_span(fixed_irs) -> None:
    ir = fixed_irs["R1"]
    for evidence in ir.evidence:
        assert evidence.span_basis == "original_unicode_codepoint_half_open"
        text = FIXED_CASES[0]["text"]
        assert text[evidence.span[0] : evidence.span[1]] == evidence.matched_text
        assert evidence.utf8_byte_span is not None
        assert evidence.utf8_byte_span[0] == len(text[: evidence.span[0]].encode("utf-8"))
        assert evidence.utf8_byte_span[1] == len(text[: evidence.span[1]].encode("utf-8"))


def test_evidence_coverage_is_100_percent() -> None:
    metrics = []
    for case in FIXED_CASES:
        metrics.append(evidence_coverage(parse_ir(case["text"]), case["text"], case["id"]))
    for variant in R8_VARIANTS:
        text = R8_TEMPLATE.format(voltage=variant)
        metrics.append(evidence_coverage(parse_ir(text), text, f"R8:{variant}"))
    for case in _expanded_irs():
        metrics.append(evidence_coverage(case["ir"], case["text"], case["id"]))
    for case in _held_out_irs():
        metrics.append(evidence_coverage(case["ir"], case["text"], case["id"]))
    combined = combine_metrics("evidence_coverage", metrics)
    assert combined.passed
    assert combined.numerator == combined.denominator
    assert combined.value == 1.0


# ---------------------------------------------------------------- 指标
def test_expanded_metrics_pass() -> None:
    expanded = _expanded_irs()
    precision_recall = required_field_metrics(expanded)
    assert precision_recall.passed, precision_recall.failures
    assert precision_recall.detail["precision"] >= 0.9
    assert precision_recall.detail["recall"] >= 0.9
    missing = missing_recall(expanded)
    assert missing.passed, missing.failures
    assert missing.numerator == missing.denominator == len(EXPANDED_CASES)
    statuses = status_metrics(expanded)
    assert statuses.passed, statuses.failures
    assert statuses.numerator == statuses.denominator


def test_held_out_has_at_least_30_and_passes() -> None:
    assert len(HELD_OUT_CASES) >= 30
    held = _held_out_irs()
    metric = held_out_metrics(held)
    assert metric.passed, metric.failures
    assert metric.numerator == metric.denominator == len(HELD_OUT_CASES)
    false_accept = unsupported_false_accept(held)
    assert false_accept.passed
    assert false_accept.numerator == 0


def test_determinism_100_percent() -> None:
    texts = [case["text"] for case in FIXED_CASES]
    texts += [R8_TEMPLATE.format(voltage=variant) for variant in R8_VARIANTS]
    texts += [case["text"] for case in EXPANDED_CASES]
    texts += [case["text"] for case in HELD_OUT_CASES]
    metric = determinism_metric(texts, parse_ir, repeats=3)
    assert metric.passed, metric.failures
    assert metric.value == 1.0


def test_canonical_serialization_excludes_runtime_fields() -> None:
    ir = parse_ir(FIXED_CASES[0]["text"])
    canonical = ir.canonical()
    assert '"trace_id"' not in canonical
    assert "generated_at" not in canonical
    assert canonical == parse_ir(FIXED_CASES[0]["text"]).canonical()
    assert json.loads(canonical)["input"]["text_sha256"] == hashlib.sha256(
        FIXED_CASES[0]["text"].encode("utf-8")
    ).hexdigest()


# ---------------------------------------------------------------- Adapter
def test_adapter_reads_m3_4_without_mutating_it() -> None:
    manifest_bytes_before = M3_4_MANIFEST.read_bytes()
    manifest_hash_before = hashlib.sha256(manifest_bytes_before).hexdigest()
    manifest = json.loads(manifest_bytes_before)
    requirement = manifest["requirement"]
    snapshot = copy.deepcopy(requirement)
    original_text = manifest["input"]["text"]

    result = adapt_v1_requirement(requirement, original_text=original_text)
    assert result.status in ("CONVERSION_SUCCESS", "CONVERSION_WITH_WARNINGS")
    assert result.ir is not None
    assert result.ir.topology.family == "timing.astable_555"
    assert result.input_unchanged is True
    assert requirement == snapshot

    manifest_hash_after = hashlib.sha256(M3_4_MANIFEST.read_bytes()).hexdigest()
    assert manifest_hash_after == manifest_hash_before


def test_adapter_fails_on_unmappable_requirement() -> None:
    broken = {"circuit_type": "ne555_astable", "supply": {}, "constraints": {}}
    result = adapt_v1_requirement(broken)
    assert result.status == "CONVERSION_FAILED"
    assert result.ir is None
    assert result.input_unchanged is True


# ----------------------------------------------------------- 器件参数模型
def test_device_parameter_verified_requires_source_metadata() -> None:
    parameter = DeviceParameter(
        parameter="input_common_mode_range",
        value={"min": -0.1, "max": 3.5},
        unit="V",
        state="VERIFIED",
        source_type="DATASHEET",
        source_id="TI-OPA333",
        datasheet_version="2024-05",
        location="page 6, table 7.5",
        verification="manual_transcription",
    )
    model = DeviceParameterModel(device_ref="U2", parameters=[parameter])
    payload = model.to_dict()
    assert payload["parameters"][0]["state"] == "VERIFIED"
    assert payload["parameters"][0]["location"] == "page 6, table 7.5"
    with pytest.raises(ValidationError):
        DeviceParameter(
            parameter="gbw",
            value=350000.0,
            state="VERIFIED",
            source_type="DATASHEET",
            source_id="TI-OPA333",
        )


def test_device_parameter_unknown_and_conflicted_states() -> None:
    unknown = DeviceParameter(parameter="slew_rate", state="UNKNOWN", unknown_reason="LIBRARY_MISSING")
    assert unknown.to_dict()["state"] == "UNKNOWN"
    with pytest.raises(ValidationError):
        DeviceParameter(parameter="slew_rate", state="UNKNOWN")
    with pytest.raises(ValidationError):
        DeviceParameter(
            parameter="gbw",
            state="UNKNOWN",
            unknown_reason="NOT_PROVIDED",
        )
    conflicted = DeviceParameter(
        parameter="output_swing",
        state="CONFLICTED",
        conflicts=[
            DeviceSource(source_type="DATASHEET", source_id="A", datasheet_version="1", location="p1"),
            DeviceSource(source_type="CATALOG", source_id="B"),
        ],
    )
    assert len(conflicted.to_dict()["conflicts"]) == 2
    with pytest.raises(ValidationError):
        DeviceParameter(
            parameter="output_swing",
            state="CONFLICTED",
            conflicts=[DeviceSource(source_type="DATASHEET", source_id="A")],
        )


# --------------------------------------------------------------- 拓扑清单
def test_five_topology_families_frozen() -> None:
    for family in (
        "timing.astable_555",
        "analog.buffer_unity",
        "analog.lowpass_rc",
        "power.ldo_linear",
        "led.constant_current",
    ):
        assert family in TOPOLOGY_FAMILIES
        assert TOPOLOGY_FAMILIES[family].supported is True
        assert TOPOLOGY_FAMILIES[family].planning_required
    assert TOPOLOGY_FAMILIES["power.buck_switching"].supported is False
    assert TOPOLOGY_FAMILIES["analog.comparator"].supported is False
    assert ("io.outputs[0].led_forward_voltage",) in TOPOLOGY_FAMILIES["led.constant_current"].planning_required
    assert ("power.input.voltage_range",) in TOPOLOGY_FAMILIES["power.ldo_linear"].planning_required


def test_package_does_not_import_netlist_or_eda() -> None:
    package = Path(__file__).resolve().parents[1] / "app" / "requirement_ir"
    for source in package.glob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert "from app.planning.netlist" not in text
        assert "from app.execution" not in text
        assert "import subprocess" not in text
        assert "lceda" not in text.lower()
