"""M4.1.1 Trace 适配层与 Trace↔EDA 审计的专项测试（不执行真实 EDA）。"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.execution import CliRecord
from app.observability import TraceRecorder, audit_trace, make_eda_call

REPO = Path(__file__).resolve().parents[2]
M4_1_1 = REPO / "scripts" / "m4_1_1"


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, M4_1_1 / filename)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def traced_e2e():
    return _load("m4_1_1_traced_e2e", "traced_e2e.py")


@pytest.fixture(scope="module")
def audit_mod():
    return _load("m4_1_1_trace_eda_audit", "trace_eda_audit.py")


def _hooks(traced_e2e, tmp_path: Path):
    recorder = TraceRecorder("run-unit", tmp_path)
    return recorder, traced_e2e.TraceHooks(
        recorder,
        project_name="M4_1_1_Trace_Integration_unit",
        run_dir=tmp_path,
        log_dir=tmp_path / "cli_logs",
        work_dir=tmp_path / "work",
        plan_dir=tmp_path / "plan",
    )


def test_install_uninstall_restores_m34_module_objects(traced_e2e, tmp_path: Path) -> None:
    import run_e2e
    import negative_reg

    originals = {
        "generate_plan": run_e2e.generate_plan,
        "place_all": run_e2e.place_all,
        "validate_netlist": run_e2e.validate_netlist,
        "close": run_e2e.close,
        "resolution_build": run_e2e.resolution.build,
        "negative_run": negative_reg.run,
        "OUT": run_e2e.OUT,
        "WORK": run_e2e.WORK,
        "PLAN_DIR": run_e2e.PLAN_DIR,
        "LOG_DIR": run_e2e.LOG_DIR,
        "GEN": negative_reg.GEN,
    }
    _, hooks = _hooks(traced_e2e, tmp_path)
    hooks.install()
    assert run_e2e.generate_plan is not originals["generate_plan"]
    assert run_e2e.place_all is not originals["place_all"]
    assert run_e2e.resolution.build is not originals["resolution_build"]
    assert negative_reg.run is not originals["negative_run"]
    assert run_e2e.OUT == tmp_path
    hooks.uninstall()
    assert run_e2e.generate_plan is originals["generate_plan"]
    assert run_e2e.place_all is originals["place_all"]
    assert run_e2e.validate_netlist is originals["validate_netlist"]
    assert run_e2e.close is originals["close"]
    assert run_e2e.resolution.build is originals["resolution_build"]
    assert negative_reg.run is originals["negative_run"]
    assert run_e2e.OUT == originals["OUT"]
    assert run_e2e.WORK == originals["WORK"]
    assert run_e2e.PLAN_DIR == originals["PLAN_DIR"]
    assert run_e2e.LOG_DIR == originals["LOG_DIR"]
    assert negative_reg.GEN == originals["GEN"]


def test_cli_call_becomes_real_trace_evidence(traced_e2e, tmp_path: Path) -> None:
    recorder, hooks = _hooks(traced_e2e, tmp_path)
    (tmp_path / "cli_logs").mkdir(parents=True, exist_ok=True)
    log_name = "050_place_components"
    stdout = '{"ok": true, "value": {"components": []}}'
    (tmp_path / "cli_logs" / f"{log_name}.json").write_text(
        json.dumps(
            {
                "ts": "2026-12-06T00:00:00+00:00",
                "argv": ["invoke", "--session", "s-1", "--code-file", "work/place.js"],
                "exitCode": 0,
                "stdout": stdout,
                "stderr": "",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    record = CliRecord(
        argv=[
            "python",
            str(REPO / "scripts" / "m4_1_1" / "cli.py"),
            "--log",
            log_name,
            "invoke",
            "--session",
            "s-1",
            "--code-file",
            str(REPO / "work" / "place.js"),
        ],
        exit_code=0,
        stdout=stdout,
        stderr="",
        parsed={"ok": True, "value": {"components": []}},
        log_name=log_name,
    )
    hooks._begin("S5", {"phase": "unit"})
    hooks.on_cli_call(record)
    hooks._end("S5", "PASS")

    events = [
        json.loads(line)
        for line in (tmp_path / "execution_trace.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    step = next(event for event in events if event.get("step") == f"eda_call:{log_name}")
    call = step["data"]["eda_call"]
    assert call["real_eda_api_called"] is True
    assert call["simulated"] is False
    assert call["session_id"] == "s-1"
    assert call["evidence_ref"]["cli_log_name"] == log_name
    assert call["evidence_ref"]["record_index"] == 0
    assert step["data"]["log_file_sha256"] == hashlib.sha256(
        (tmp_path / "cli_logs" / f"{log_name}.json").read_bytes()
    ).hexdigest()
    # 路径已相对化，不泄露仓库绝对路径
    assert all(str(REPO) not in str(arg) for arg in step["data"]["cli_argv"])
    assert audit_trace(tmp_path / "execution_trace.jsonl")["final_status"] == "COMPLETE"


def test_finalize_open_marks_unknown_not_interrupted(traced_e2e, tmp_path: Path) -> None:
    recorder, hooks = _hooks(traced_e2e, tmp_path)
    hooks._begin("S5", {"phase": "unit"})
    hooks._step("S5", "partial", "PASS", {"x": 1})
    hooks.finalize_open(reason="unit test interruption")
    result = audit_trace(tmp_path / "execution_trace.jsonl")
    assert result["final_by_stage"]["S5"] == "UNKNOWN"
    assert result["final_status"] == "COMPLETE"
    assert all(issue["code"] != "UNCLOSED_STAGE" for issue in result["issues"])


def test_audit_flags_eda_call_without_trace(audit_mod, tmp_path: Path) -> None:
    _write_synthetic_run(tmp_path, call_count=2, evidence_indices=[0])
    result = audit_mod.audit_run(tmp_path)
    codes = [item["code"] for item in result["anomalies"]]
    assert "EDA_CALL_WITHOUT_TRACE" in codes
    assert result["summary"]["verdict"] == "FAIL"
    assert result["bidirectional"]["eda_calls"] == 2
    assert result["bidirectional"]["trace_calls"] == 1


def test_audit_flags_simulated_evidence_in_real_run(audit_mod, tmp_path: Path) -> None:
    _write_synthetic_run(tmp_path, call_count=1, evidence_indices=[0], simulated=True)
    result = audit_mod.audit_run(tmp_path)
    codes = [item["code"] for item in result["anomalies"]]
    assert "SIMULATED_IN_REAL_RUN" in codes
    assert result["summary"]["verdict"] == "FAIL"


def test_manifest_history_compares_bare_hashes_not_captured_at(
    traced_e2e, tmp_path: Path, monkeypatch
) -> None:
    import run_e2e

    monkeypatch.setattr(run_e2e, "OUT", tmp_path)

    class FakeCli:
        records: list = []

    history = {"scripts/m3_0": {"cli.py": "abc"}, "m3_2_project": {"eprj3": "def"}}
    pre = {"captured_at": "2026-12-06T00:00:00+00:00", "history": history}
    post = {"captured_at": "2026-12-06T01:00:00+00:00", "history": history}
    manifest = traced_e2e.build_manifest(
        {},
        argparse.Namespace(interactive=False),
        FakeCli(),
        datetime.now(timezone.utc),
        datetime.now(timezone.utc),
        pre,
        post,
        {},
        {},
    )
    assert manifest["historyHashes"]["before"] == history
    assert manifest["historyHashes"]["after"] == history
    assert manifest["historyHashes"]["unchanged"] is True


def _write_synthetic_run(
    run_dir: Path,
    *,
    call_count: int,
    evidence_indices: list[int],
    simulated: bool = False,
) -> None:
    log_dir = run_dir / "cli_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    recorder = TraceRecorder("run-synth", run_dir)
    scope = recorder.start_stage("S5", 1)
    calls = []
    for index in range(call_count):
        log_name = f"050_call_{index}"
        stdout = f'{{"ok": true, "value": {{"index": {index}}}}}'
        (log_dir / f"{log_name}.json").write_text(
            json.dumps(
                {
                    "ts": "2026-12-06T00:00:00+00:00",
                    "argv": ["invoke", "--session", f"s-{index}"],
                    "exitCode": 0,
                    "stdout": stdout,
                    "stderr": "",
                }
            ),
            encoding="utf-8",
        )
        calls.append({"argv": ["invoke"], "exitCode": 0, "logName": log_name})
        if index not in evidence_indices:
            continue
        evidence = make_eda_call(
            operation="unit",
            request=["invoke", "--session", f"s-{index}"],
            response=None if simulated else stdout,
            cli_log_name=log_name,
            record_index=index,
            session_id=f"s-{index}",
            simulated=simulated,
        ).to_dict()
        step = scope.step(
            f"eda_call:{log_name}",
            data={
                "eda_call": evidence,
                "cli_argv": ["invoke", "--session", f"s-{index}"],
                "log_stdout_sha256": hashlib.sha256(stdout.encode("utf-8")).hexdigest(),
                "log_file_sha256": hashlib.sha256(
                    (log_dir / f"{log_name}.json").read_bytes()
                ).hexdigest(),
            },
        )
        step.mark_terminal("PASS")
    scope.end("PASS")
    recorder.close()
    (run_dir / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": "run-synth",
                "project": {},
                "cliLogs": {"calls": calls},
                "frozenIntegrity": {"unchanged": True},
                "terminal": {},
                "m4_1_1": {"run_id": "run-synth"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
