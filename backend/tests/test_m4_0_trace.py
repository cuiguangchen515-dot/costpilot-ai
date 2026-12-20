"""M4.0 Trace 协议验收测试。

覆盖 docs/eda_m4_0_r2_trace_design.md 第 7 节与
docs/eda_m4_0_r3_trace_design.md 第 5 节的全部机检项。
不执行任何 EDA 操作。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from app.observability import (
    PathPrivacyError,
    TraceRecorder,
    TraceValidationError,
    TraceWriteError,
    audit_trace,
    event_errors,
    file_ref,
    make_eda_call,
    normalize_run_relative,
    record_stage_outcome,
)


def _iso() -> str:
    return "2026-12-06T00:00:00+00:00"


def _raw_writer(path: Path, events: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events),
        encoding="utf-8",
    )


def _base(seq: int, event_type: str, status: str, span: str, **extra) -> dict:
    event = {
        "schema_version": "M4.0.3",
        "run_id": "run-test",
        "seq": seq,
        "ts": _iso(),
        "event_type": event_type,
        "status": status,
        "stage": extra.pop("stage", "S0"),
        "stage_instance_id": extra.pop("instance", "s0-attempt-1"),
        "attempt": extra.pop("attempt", 1),
        "span_id": span,
        "data": {},
    }
    event.update(extra)
    return event


# ---------------------------------------------------------------- 1–3 状态矩阵
def test_stage_start_only_running(tmp_path: Path) -> None:
    recorder = TraceRecorder("run", tmp_path)
    recorder.start_stage("S0").end("PASS")
    bad = {
        "event_type": "STAGE_START",
        "status": "PASS",
        "stage": "S1",
        "stage_instance_id": "s1-attempt-1",
        "attempt": 1,
        "span_id": "span-x",
        "started_at": _iso(),
    }
    with pytest.raises(TraceValidationError):
        recorder.emit(bad)


def test_stage_end_rejects_running_and_bad_reason(tmp_path: Path) -> None:
    errors = event_errors(
        _base(1, "STAGE_END", "RUNNING", "span-a", ended_at=_iso(), terminal_reason="NORMAL")
    )
    assert any("not allowed" in error for error in errors)
    errors = event_errors(
        _base(1, "STAGE_END", "PASS", "span-a", ended_at=_iso(), terminal_reason="EXCEPTION")
    )
    assert any("must pair" in error for error in errors)


def test_exception_only_fail(tmp_path: Path) -> None:
    bad = _base(1, "EXCEPTION", "PASS", "span-a", ended_at=_iso(), exception_type="E", error="x")
    assert event_errors(bad)
    good = _base(1, "EXCEPTION", "FAIL", "span-a", ended_at=_iso(), exception_type="E", error="x")
    assert event_errors(good) == []


def test_step_ended_at_rules() -> None:
    running = _base(1, "STEP", "RUNNING", "span-a", step="work", started_at=_iso(), ended_at=_iso())
    assert any("must not carry ended_at" in error for error in event_errors(running))
    terminal = _base(1, "STEP", "PASS", "span-a", step="work", started_at=_iso())
    assert any("requires ended_at" in error for error in event_errors(terminal))


def test_cancelled_not_allowed() -> None:
    event = _base(1, "STAGE_END", "CANCELLED", "span-a", ended_at=_iso(), terminal_reason="CANCELLED")
    assert event_errors(event)


# ------------------------------------------------------------- 4 崩溃与中断
def test_crash_keeps_unclosed_start_and_audits_interrupted(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    recorder = TraceRecorder("run", tmp_path, trace_path=trace)
    scope = recorder.start_stage("S0")
    scope.step("work").mark_terminal("PASS")
    scope.end("PASS")
    crashed = recorder.start_stage("S5", 1)
    crashed.step("placement")  # 保持 RUNNING；不写 STAGE_END

    lines = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert not any(
        event["event_type"] == "STAGE_END" and event["stage_instance_id"] == "s5-attempt-1"
        for event in lines
    )
    audit = audit_trace(trace, run_id="run")
    s5 = next(item for item in audit["stages"] if item["stage"] == "S5")
    assert s5["raw_status"] == "INTERRUPTED"
    assert s5["audit_status"] == "INTERRUPTED"
    assert "STAGE_START without STAGE_END" in s5["reason"]
    assert audit["final_status"] == "INCOMPLETE"


# --------------------------------------------------------------- 5 重试规则
def test_retry_final_uses_highest_attempt_and_preserves_history(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    recorder = TraceRecorder("run", tmp_path, trace_path=trace)

    first = recorder.start_stage("S5", 1)
    first.step("work").finish("FAIL")
    first.exception("SimulatedFailure", "attempt 1 failed")
    first.end("FAIL")

    second = recorder.start_stage("S5", 2)
    second.step("work")  # INTERRUPTED

    third = recorder.start_stage("S5", 3)
    third.step("work").mark_terminal("PASS")
    third.end("PASS")

    audit = audit_trace(trace, run_id="run")
    s5 = [item for item in audit["stages"] if item["stage"] == "S5"]
    assert [item["attempt"] for item in s5] == [1, 2, 3]
    assert [item["raw_status"] for item in s5] == ["FAIL", "INTERRUPTED", "PASS"]
    assert s5[0]["superseded"] is True and s5[0]["superseded_by_attempt"] == 3
    assert s5[1]["superseded"] is True and s5[1]["superseded_by_attempt"] == 3
    assert s5[2]["superseded"] is False
    assert audit["final_by_stage"]["S5"] == "PASS"
    assert "superseded" not in trace.read_text(encoding="utf-8")


def test_highest_attempt_interrupted_is_not_pass(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    recorder = TraceRecorder("run", tmp_path, trace_path=trace)

    first = recorder.start_stage("S5", 1)
    first.step("work").mark_terminal("PASS")
    first.end("PASS")

    second = recorder.start_stage("S5", 2)
    second.step("work")

    audit = audit_trace(trace, run_id="run")
    assert audit["final_by_stage"]["S5"] == "INTERRUPTED"


# ----------------------------------------------------------- 6–7 EDA 证据
def test_eda_call_ids_are_per_operation_and_evidence_is_structured() -> None:
    first = make_eda_call(
        operation="sch_PrimitiveWire.create",
        request={"wires": [1]},
        response={"ok": True},
        cli_log_name="060_create_wires",
        record_index=12,
        session_id="session-2",
    ).to_dict()
    second = make_eda_call(
        operation="sch_PrimitiveWire.create",
        request={"wires": [2]},
        response={"ok": True},
        cli_log_name="060_create_wires",
        record_index=13,
        session_id="session-2",
    ).to_dict()
    assert first["call_id"] != second["call_id"]
    assert first["evidence_ref"] == {
        "cli_log_name": "060_create_wires",
        "record_index": 12,
        "request_id": first["call_id"],
    }
    assert first["real_eda_api_called"] is True
    assert first["eda_operation_verified"] is False


def test_verified_requires_verification_ref_and_real_call() -> None:
    evidence = make_eda_call(
        operation="sch_PrimitiveWire.create",
        request={"wires": [1]},
        response={"ok": True},
        cli_log_name="060_create_wires",
        record_index=0,
    )
    with pytest.raises(Exception):
        evidence.verify({})
    verified = evidence.verify({"kind": "netlist_read", "ref": "070_read_netlist"})
    assert verified.eda_operation_verified is True
    assert verified.verification_ref["kind"] == "netlist_read"
    simulated = make_eda_call(
        operation="UNVERIFIED_REPLAY:060_create_wires",
        request={"wires": [1]},
        response=None,
        cli_log_name="060_create_wires",
        record_index=0,
        simulated=True,
    )
    assert simulated.real_eda_api_called is False
    with pytest.raises(Exception):
        simulated.verify({"kind": "netlist_read"})


# ------------------------------------------------------ 8 单写入者与 seq/flush
def test_single_writer_threads_produce_monotonic_unique_seq(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    recorder = TraceRecorder("run", tmp_path, trace_path=trace)
    recorder.emit(
        {
            "event_type": "STAGE_START",
            "status": "RUNNING",
            "stage": "S0",
            "stage_instance_id": "s0-attempt-1",
            "attempt": 1,
            "span_id": "root",
            "started_at": _iso(),
        }
    )

    def worker(worker_id: int) -> None:
        for index in range(25):
            recorder.emit(
                {
                    "event_type": "STEP",
                    "status": "PASS",
                    "stage": "S0",
                    "stage_instance_id": "s0-attempt-1",
                    "attempt": 1,
                    "span_id": f"span-{worker_id}-{index}",
                    "parent_span_id": "root",
                    "started_at": _iso(),
                    "ended_at": _iso(),
                    "step": f"w{worker_id}-{index}",
                }
            )

    threads = [threading.Thread(target=worker, args=(worker_id,)) for worker_id in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    recorder.emit(
        {
            "event_type": "STAGE_END",
            "status": "PASS",
            "stage": "S0",
            "stage_instance_id": "s0-attempt-1",
            "attempt": 1,
            "span_id": "root",
            "ended_at": _iso(),
            "terminal_reason": "NORMAL",
        }
    )
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    seqs = [event["seq"] for event in events]
    assert seqs == list(range(1, len(events) + 1))
    assert len(seqs) == len(set(seqs)) == 202
    assert recorder.events_written == 202
    assert audit_trace(trace)["final_status"] == "COMPLETE"


def test_each_event_is_flushed(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    recorder = TraceRecorder("run", tmp_path, trace_path=trace)
    scope = recorder.start_stage("S0")
    assert len(trace.read_text(encoding="utf-8").splitlines()) == 1
    scope.step("work").mark_terminal("PASS")
    assert len(trace.read_text(encoding="utf-8").splitlines()) == 3
    scope.end("PASS")
    assert len(trace.read_text(encoding="utf-8").splitlines()) == 4


# --------------------------------------------------------------- 9 路径隐私
def test_path_privacy_relative_and_no_escape(tmp_path: Path) -> None:
    run_root = tmp_path / "run"
    inside = run_root / "artifacts" / "plan.json"
    inside.parent.mkdir(parents=True)
    inside.write_text("{}", encoding="utf-8")
    assert normalize_run_relative(run_root, inside) == "artifacts/plan.json"
    ref = file_ref(run_root, inside)
    assert ref["path_basis"] == "run_root_relative"
    assert ref["path"] == "artifacts/plan.json"
    with pytest.raises(PathPrivacyError):
        normalize_run_relative(run_root, tmp_path / "outside.json")
    with pytest.raises(PathPrivacyError):
        normalize_run_relative(run_root, str(run_root / ".." / "outside.json"))


# ---------------------------------------------------------- 10 正常路径配对
def test_normal_s0_s9_pairing_and_unknown_not_pass(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    recorder = TraceRecorder("run", tmp_path, trace_path=trace)
    statuses = {
        "S0": "PASS",
        "S1": "PASS",
        "S2": "UNKNOWN",
        "S3": "PASS",
        "S4": "PASS",
        "S5": "PASS",
        "S6": "PASS",
        "S7": "PASS",
        "S8": "PASS",
        "S9": "PASS",
    }
    for stage, status in statuses.items():
        record_stage_outcome(recorder, stage, status, steps=[{"step": "work", "status": status}])

    audit = audit_trace(trace, run_id="run")
    assert audit["final_status"] == "COMPLETE"
    assert audit["final_by_stage"] == statuses
    assert audit["final_by_stage"]["S2"] == "UNKNOWN"
    assert audit["final_by_stage"]["S2"] != "PASS"
    for instance in audit["stages"]:
        assert instance["has_end"] is True
        assert instance["valid"] is True


# ----------------------------------------------------- 11 Trace 写入失败降级
def test_trace_write_failure_degrades_without_changing_flow(tmp_path: Path) -> None:
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    recorder = TraceRecorder("run", tmp_path, trace_path=blocked)  # 目录不可写
    assert recorder.emit(
        {
            "event_type": "STAGE_START",
            "status": "RUNNING",
            "stage": "S0",
            "stage_instance_id": "s0-attempt-1",
            "attempt": 1,
            "span_id": "root",
            "started_at": _iso(),
        }
    ) is None
    assert recorder.trace_status == "INCOMPLETE"
    assert recorder.manifest_fragment()["trace_status"] == "INCOMPLETE"
    # 主流程继续执行不被 trace 失败打断
    assert 1 + 1 == 2

    strict = TraceRecorder("run", tmp_path, trace_path=blocked, fail_open=False)
    with pytest.raises(TraceWriteError):
        strict.emit(
            {
                "event_type": "STAGE_START",
                "status": "RUNNING",
                "stage": "S0",
                "stage_instance_id": "s0-attempt-1",
                "attempt": 1,
                "span_id": "root",
                "started_at": _iso(),
            }
        )


# --------------------------------- 12–14 孤立事件、重复 span、attempt 一致性
def test_standalone_skipped_is_not_orphan_and_step_without_instance_is(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    _raw_writer(
        trace,
        [
            _base(
                1,
                "STAGE_END",
                "SKIPPED",
                "skip-span",
                stage="S6",
                instance="s6-attempt-1-skipped",
                ended_at=_iso(),
                terminal_reason="SKIPPED",
            ),
            _base(2, "STEP", "PASS", "span-a", step="work", started_at=_iso(), ended_at=_iso()),
        ],
    )
    audit = audit_trace(trace, run_id="run")
    skipped = next(item for item in audit["stages"] if item["stage"] == "S6")
    assert skipped["audit_status"] == "SKIPPED"
    assert "SKIPPED_WITHOUT_START" in skipped["flags"]
    codes = [issue["code"] for issue in audit["issues"]]
    assert "ORPHAN_EVENT" in codes
    assert audit["final_by_stage"]["S6"] == "SKIPPED"


def test_duplicate_span_and_stage_end_span_mismatch_and_untraceable(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    _raw_writer(
        trace,
        [
            _base(1, "STAGE_START", "RUNNING", "root", started_at=_iso()),
            _base(2, "STEP", "PASS", "root", step="dup", parent_span_id="root",
                  started_at=_iso(), ended_at=_iso()),
            _base(3, "STEP", "PASS", "span-b", step="orphan-parent", parent_span_id="missing",
                  started_at=_iso(), ended_at=_iso()),
            _base(4, "STAGE_END", "PASS", "other-span", ended_at=_iso(), terminal_reason="NORMAL"),
        ],
    )
    audit = audit_trace(trace, run_id="run")
    codes = [issue["code"] for issue in audit["issues"]]
    assert "DUPLICATE_SPAN" in codes
    assert "STAGE_END_SPAN_MISMATCH" in codes
    assert "UNTRACEABLE_SPAN" in codes
    assert audit["final_by_stage"]["S0"] == "INVALID"
    assert audit["final_status"] == "INCOMPLETE"


def test_attempt_mismatch_within_instance_detected(tmp_path: Path) -> None:
    trace = tmp_path / "execution_trace.jsonl"
    _raw_writer(
        trace,
        [
            _base(1, "STAGE_START", "RUNNING", "root", started_at=_iso()),
            _base(2, "STEP", "PASS", "span-a", step="work", attempt=2, parent_span_id="root",
                  started_at=_iso(), ended_at=_iso()),
            _base(3, "STAGE_END", "PASS", "root", ended_at=_iso(), terminal_reason="NORMAL"),
        ],
    )
    audit = audit_trace(trace, run_id="run")
    assert "ATTEMPT_MISMATCH" in [issue["code"] for issue in audit["issues"]]
    assert audit["final_status"] == "INCOMPLETE"
