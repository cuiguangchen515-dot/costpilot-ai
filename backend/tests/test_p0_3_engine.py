"""P0-MVP.3 引擎接入验收测试。

不执行真实 EDA / ngspice；真实端到端证据由 scripts/p0/run_case.py 生成，
写入 data/p0_designs/<design_id>/ 并登记在验收文档中。
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import pytest

from app.design.adapters import CallableAdapter, StageContext, StageOutcome
from app.design.adapters import device_overlay
from app.design.adapters.m4 import (
    _copy_template_project,
    ComparisonAdapter,
    EdaBindingAdapter,
    M4Config,
    ParameterAdapter,
    RequirementAdapter,
    SelectionAdapter,
    TopologyAdapter,
    register_m4_adapters,
)
from app.design.adapters.rc_candidates import enumerate_rc_candidates, parse_quantity
from app.design.orchestrator import DesignOrchestrator
from app.design.store import DesignStore


def _adapter(stage_key: str, outcome):
    return CallableAdapter(stage_key, lambda ctx: outcome)


def _context(store: DesignStore, task, supplied: dict) -> StageContext:
    return StageContext(
        task=task,
        stage_key="REQUIREMENT",
        attempt=1,
        input_refs=[],
        prior_artifacts=[],
        supplied_input=supplied,
        design_dir=store.design_dir(task.design_id),
        store=store,
    )


# ------------------------------------------------------------------ 器件与枚举
def test_overlay_devices_are_real_and_verified():
    overlay = device_overlay.load_overlay()
    assert overlay.meta["status"] == "VERIFIED_READONLY"
    assert {"R_8K2", "R_7K5", "R_9K1", "C_22N", "C_33N"} <= set(overlay.devices)
    for device in overlay.devices.values():
        assert len(device.device_uuid) == 32
        assert [p.number for p in device.pins] == [p.number for p in device.pads]
        assert device.evidence


def test_parse_quantity_units():
    assert parse_quantity("8.2k", kind="resistor") == pytest.approx(8200)
    assert parse_quantity("10nF", kind="capacitor") == pytest.approx(10e-9)
    assert parse_quantity("6.8uF", kind="capacitor") == pytest.approx(6.8e-6)
    assert parse_quantity("270", kind="resistor") == pytest.approx(270)
    assert parse_quantity("NE555", kind="resistor") is None


def test_2khz_enumeration_finds_two_real_pairs():
    registry = device_overlay.merged_registry()
    result = enumerate_rc_candidates(2000.0, 100.0, 100_000.0, registry)
    viable = [item for item in result["candidates"] if item["viable"]]
    assert result["combination_count"] == 35
    assert result["viable_count"] == 2
    assert viable[0]["candidate_id"] == "R_8K2+C_10N"
    assert viable[0]["rank"] == 1
    assert viable[0]["error_pct"] == pytest.approx(-2.9543, abs=1e-3)
    assert viable[0]["cutoff_hz"] == pytest.approx(1 / (2 * math.pi * 8200 * 10e-9), rel=1e-9)
    # 真正枚举了不同组合，不是同一组参数复制。
    assert len({item["candidate_id"] for item in result["candidates"]}) == 35


def test_2khz_with_1k_source_has_no_viable_pair():
    registry = device_overlay.merged_registry()
    result = enumerate_rc_candidates(2000.0, 1000.0, 100_000.0, registry)
    assert result["viable_count"] == 0
    assert result["best"] is None
    closest = result["candidates"][0]
    assert closest["candidate_id"] == "R_8K2+C_10N"
    assert closest["viable"] is False
    assert any("可行区间" in reason for reason in closest["reject_reasons"])


def test_1khz_fallback_uses_verified_base_devices():
    registry = device_overlay.merged_registry()
    result = enumerate_rc_candidates(1000.0, 1000.0, 100_000.0, registry)
    assert result["viable_count"] == 1
    best = result["best"]
    assert best["candidate_id"] == "R_10K+C_15N"
    assert best["cutoff_hz"] == pytest.approx(1061.03, rel=1e-4)


# ------------------------------------------------------------------ 需求与输入
def test_requirement_returns_needs_input_then_resumes(tmp_path: Path):
    store = DesignStore(tmp_path / "designs", fsync=False)
    task = store.create_task("RC低通滤波器，截止频率2kHz")
    adapter = RequirementAdapter()

    outcome = adapter.run(_context(store, task, {}))
    assert outcome.status == "NEEDS_INPUT"
    assert outcome.error["code"] == "DESIGN_INPUT_REQUIRED"
    assert "source_impedance" in outcome.error["message"]

    outcome = adapter.run(
        _context(store, task, {"source_impedance": 100, "load": 100_000})
    )
    assert outcome.status == "PASS"
    ir = outcome.outputs["requirement_ir"]
    assert ir["design_requirements"]["io.inputs[0].source_impedance"]["value"] == 100
    assert ir["design_requirements"]["io.outputs[0].load"]["value"] == 100_000
    detail = store.design_dir(task.design_id) / outcome.evidence_refs[0]
    assert detail.exists()
    payload = json.loads(detail.read_text(encoding="utf-8"))
    assert payload["requirement_ir"]["status"]["overall_status"] == "OK"


def test_requirement_does_not_invent_missing_values(tmp_path: Path):
    store = DesignStore(tmp_path / "designs", fsync=False)
    task = store.create_task("RC低通滤波器，截止频率2kHz")
    outcome = RequirementAdapter().run(_context(store, task, {"load": 100_000}))
    assert outcome.status == "NEEDS_INPUT"
    assert "source_impedance" in outcome.error["message"]


# ------------------------------------------------------------------ 编排链路
def test_orchestrator_reaches_binding_and_blocks_at_eda(tmp_path: Path):
    store = DesignStore(tmp_path / "designs", fsync=False)
    task = store.create_task("RC低通滤波器，截止频率2kHz")
    orchestrator = DesignOrchestrator(store)
    config = M4Config(eda_exe=Path("Z:/missing/lceda-pro.exe"))
    for adapter in (
        RequirementAdapter(),
        TopologyAdapter(),
        ParameterAdapter(config),
        SelectionAdapter(config),
        _adapter("SPICE_SIMULATION", StageOutcome.passed({"result": {"status": "PASS"}})),
        ComparisonAdapter(),
        EdaBindingAdapter(config),
        _adapter(
            "SCHEMATIC_GENERATION",
            StageOutcome.blocked("EDA_NOT_AVAILABLE", "test keeps EDA disabled"),
        ),
    ):
        orchestrator.register(adapter)

    result = orchestrator.resume(
        task.design_id, supplied_input={"source_impedance": 100, "load": 100_000}
    )
    assert result.overall_status == "BLOCKED"
    statuses = {stage.stage_key: stage.status for stage in result.stages}
    assert statuses["REQUIREMENT"] == "PASS"
    assert statuses["PARAMETER_CALC"] == "PASS"
    assert statuses["COMPONENT_SELECTION"] == "PASS"
    assert statuses["SPICE_SIMULATION"] == "PASS"
    assert statuses["OPTION_COMPARISON"] == "PASS"
    assert statuses["EDA_BINDING"] == "PASS"
    assert statuses["SCHEMATIC_GENERATION"] == "BLOCKED"

    design_dir = store.design_dir(result.design_id)
    comparison = json.loads(
        (design_dir / "artifacts/OPTION_COMPARISON/1/comparison_report.json").read_text(
            encoding="utf-8"
        )
    )
    assert comparison["recommended_option_id"] == "r01:R_8K2+C_10N"
    assert comparison["comparison"]["ranking"][0] == "r01:R_8K2+C_10N"

    binding = json.loads(
        (design_dir / "artifacts/EDA_BINDING/1/schematic_plan.json").read_text(encoding="utf-8")
    )
    assert binding["binding"]["status"] == "BOUND"
    assert binding["comparison_recommended"] == "R_8K2+C_10N"
    comps = {c["refdes"]: c for c in binding["schematic_plan"]["components"]}
    assert comps["R1"]["device_key"] == "R_8K2"
    assert comps["C1"]["device_key"] == "C_10N"


def test_orchestrator_2khz_with_1k_source_blocks_at_parameter(tmp_path: Path):
    store = DesignStore(tmp_path / "designs", fsync=False)
    task = store.create_task("RC低通滤波器，截止频率2kHz")
    orchestrator = DesignOrchestrator(store)
    config = M4Config(eda_exe=Path("Z:/missing/lceda-pro.exe"))
    register_m4_adapters(orchestrator, config)
    result = orchestrator.resume(
        task.design_id, supplied_input={"source_impedance": 1000, "load": 100_000}
    )
    assert result.overall_status == "BLOCKED"
    assert result.stage("PARAMETER_CALC").status == "BLOCKED"
    assert result.stage("PARAMETER_CALC").last_attempt.error["code"] == "NO_REAL_DEVICE_PAIR"
    assert result.stage("COMPONENT_SELECTION").status == "PENDING"


# ------------------------------------------------------------------ 模板降级
def test_template_copy_is_read_only_and_renamed(tmp_path: Path):
    template_dir = tmp_path / "template" / "blank"
    template_dir.mkdir(parents=True)
    eprj3 = template_dir / "blank.eprj3"
    eprj3.write_text(
        json.dumps({"name": "blank", "profile": {"schematics": {}}}), encoding="utf-8"
    )
    before = eprj3.read_bytes()
    config = M4Config(eda_root=tmp_path / "projects", eda_template=eprj3)
    copied, info = _copy_template_project(config, "P0_COPY")
    assert copied.name == "P0_COPY.eprj3"
    assert copied.parent.name == "P0_COPY"
    payload = json.loads(copied.read_text(encoding="utf-8"))
    assert payload["name"] == "P0_COPY"
    assert eprj3.read_bytes() == before
    assert info["template_sha256_before"] == info["template_sha256_after"]
    # 再次复制同名工程必须拒绝覆盖。
    with pytest.raises(Exception):
        _copy_template_project(config, "P0_COPY")
