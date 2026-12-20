"""P0-MVP.2 统一编排器验收测试。

覆盖 ``docs/p0_1_trace_contract.md`` 第 8 节全部机检项，以及并发、进程中断恢复、
幂等提交、产物冲突、依赖强制与 MODIFY_DESIGN 继承等工程约束。

不执行任何 EDA 操作，不依赖外部工具。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Callable

import pytest

from app.design import (
    ApplicabilityLocked,
    ApplicabilityReason,
    ArtifactConflict,
    DependencyNotMet,
    DesignStore,
    DesignTask,
    PreferenceSpec,
    RequirementSpec,
    STAGE_ORDER,
    StageAlreadyRunning,
    StageTerminal,
    TaskValidationError,
    trace_status_for,
)
from app.design.adapters import CallableAdapter, StageContext, StageOutcome
from app.design.orchestrator import DesignOrchestrator, _trace_progress
from app.observability import event_errors


# ------------------------------------------------------------------ 辅助
def read_trace(design_dir: Path) -> list[dict[str, Any]]:
    path = design_dir / "execution_trace.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def adapter(stage_key: str, outcome: Any) -> CallableAdapter:
    def worker(context: StageContext) -> Any:
        return outcome(context) if callable(outcome) else outcome

    return CallableAdapter(stage_key, worker)


def sequence_adapter(stage_key: str, *outcomes: Any) -> CallableAdapter:
    cursor = {"index": 0}

    def worker(context: StageContext) -> Any:
        index = min(cursor["index"], len(outcomes) - 1)
        cursor["index"] += 1
        item = outcomes[index]
        return item(context) if callable(item) else item

    return CallableAdapter(stage_key, worker)


def pass_adapters(stages: tuple[str, ...] = STAGE_ORDER[:-1]) -> list[CallableAdapter]:
    return [
        CallableAdapter(stage, lambda context, key=stage: StageOutcome.passed({"stage": key}))
        for stage in stages
    ]


def run_full_pass(store: DesignStore, text: str = "5V 供电 1kHz RC 低通滤波器") -> DesignTask:
    task = store.create_task(text)
    orchestrator = DesignOrchestrator(store, pass_adapters())
    return orchestrator.run(task.design_id)


@pytest.fixture()
def store(tmp_path: Path) -> DesignStore:
    return DesignStore(tmp_path / "designs")


# ------------------------------------------------------- 1. 必填字段校验
def test_design_task_rejects_missing_required_fields(store: DesignStore) -> None:
    payload = DesignTask.new("5V 1kHz RC lowpass").to_dict()
    for field in (
        "schema_version",
        "contract_version",
        "capability_matrix_version",
        "design_id",
        "task_type",
        "requirement",
        "preferences",
        "stages",
        "trace",
    ):
        broken = dict(payload)
        broken.pop(field)
        with pytest.raises(TaskValidationError):
            DesignTask.from_dict(broken)


def test_design_task_has_exactly_ten_ordered_stages(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    assert tuple(stage.stage_key for stage in task.stages) == STAGE_ORDER
    assert task.stage("MODIFICATION").applicable is False
    assert task.stage("MODIFICATION").status == "SKIPPED"
    assert task.overall_status == "CREATED"


# ------------------------------------------------- 2. 权重范围与总和校验
def test_preferences_weights_out_of_range_or_sum() -> None:
    with pytest.raises(TaskValidationError):
        PreferenceSpec.create({"cost": 0.5, "area": 0.4})
    with pytest.raises(TaskValidationError):
        PreferenceSpec.create({"cost": 1.2})
    with pytest.raises(TaskValidationError):
        PreferenceSpec.create({"cost": 0.5, "not_a_dimension": 0.5})

    payload = DesignTask.new("5V RC lowpass").to_dict()
    payload["preferences"]["weights"] = {"cost": 0.5, "area": 0.4}
    with pytest.raises(TaskValidationError):
        DesignTask.from_dict(payload)


# --------------------------------------------- 3. 阶段顺序与依赖强制
def test_stage_order_and_dependency_enforced(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    design_id = task.design_id

    with pytest.raises(DependencyNotMet):
        store.begin_stage(design_id, "PARAMETER_CALC")
    with pytest.raises(DependencyNotMet):
        store.begin_stage(design_id, "TOPOLOGY_PLAN")

    store.begin_stage(design_id, "REQUIREMENT")
    with pytest.raises(StageAlreadyRunning):
        store.begin_stage(design_id, "REQUIREMENT")
    store.finish_stage(design_id, "REQUIREMENT", 1, "PASS")

    store.begin_stage(design_id, "TOPOLOGY_PLAN")
    with pytest.raises(StageAlreadyRunning):
        store.begin_stage(design_id, "PARAMETER_CALC")
    store.finish_stage(design_id, "TOPOLOGY_PLAN", 1, "PASS")

    with pytest.raises(DependencyNotMet):
        store.begin_stage(design_id, "COMPONENT_SELECTION")


def test_orchestrator_runs_stages_in_fixed_order(store: DesignStore) -> None:
    task = run_full_pass(store)
    assert task.overall_status == "PASS"
    events = read_trace(store.design_dir(task.design_id))
    starts = [event["stage"] for event in events if event["event_type"] == "STAGE_START"]
    assert starts == list(STAGE_ORDER[:-1])


# ------------------------------- 4. NEEDS_INPUT/BLOCKED/UNSUPPORTED 持久化
@pytest.mark.parametrize("status", ["NEEDS_INPUT", "BLOCKED"])
def test_non_pass_states_persist_to_task_and_trace(store: DesignStore, status: str) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store,
        [adapter("REQUIREMENT", StageOutcome.failed(status, "MISSING_PARAMETER", "源阻抗缺失"))],
    )
    result = orchestrator.run(task.design_id)
    assert result.overall_status == status
    assert result.stage("REQUIREMENT").status == status
    assert result.errors and result.errors[0].code == "MISSING_PARAMETER"
    assert result.artifacts == []

    events = read_trace(store.design_dir(task.design_id))
    end = [event for event in events if event["event_type"] == "STAGE_END"][-1]
    assert end["status"] == "UNKNOWN"
    assert end["data"]["outcome"] == status
    assert end["data"]["error"]["code"] == "MISSING_PARAMETER"


def test_unsupported_stage_marks_task_and_skips_downstream(store: DesignStore) -> None:
    task = store.create_task("需要没有 SPICE 模型的拓扑")
    orchestrator = DesignOrchestrator(
        store,
        [
            adapter("REQUIREMENT", StageOutcome.passed({"requirement": "ok"})),
            adapter("TOPOLOGY_PLAN", StageOutcome.failed("UNSUPPORTED", "NO_SPICE_MODEL", "没有可用 SPICE 模型")),
        ],
    )
    result = orchestrator.run(task.design_id)
    assert result.overall_status == "UNSUPPORTED"
    assert result.stage("TOPOLOGY_PLAN").status == "UNSUPPORTED"
    for stage_key in STAGE_ORDER[2:]:
        stage = result.stage(stage_key)
        if stage.required:
            assert stage.status == "SKIPPED"
            assert stage.applicability_reason is not None
    assert all(artifact.produced_by_stage != "SPICE_SIMULATION" for artifact in result.artifacts)
    events = read_trace(store.design_dir(task.design_id))
    assert any(
        event["event_type"] == "STAGE_END"
        and event["stage"] == "OPTION_COMPARISON"
        and event["status"] == "SKIPPED"
        for event in events
    )


# ------------------------------------------------ 5. 重试保留历史 attempt
def test_retry_creates_attempt_two_and_keeps_attempt_one(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store,
        [
            sequence_adapter(
                "REQUIREMENT",
                StageOutcome.needs_input("MISSING_PARAMETER", "源阻抗/负载缺失"),
                StageOutcome.passed({"requirement": "ok"}),
            )
        ]
        + pass_adapters(STAGE_ORDER[1:-1]),
    )
    first = orchestrator.run(task.design_id)
    assert first.overall_status == "NEEDS_INPUT"
    attempt_one = first.stage("REQUIREMENT").attempts[0].to_dict()
    trace_before = read_trace(store.design_dir(task.design_id))

    second = orchestrator.resume(task.design_id, supplied_input={"source_impedance": 50})
    stage = second.stage("REQUIREMENT")
    assert stage.status == "PASS"
    assert stage.current_attempt == 2
    assert stage.attempts[0].to_dict() == attempt_one
    assert stage.attempts[1].status == "PASS"
    assert second.overall_status == "PASS"

    trace_after = read_trace(store.design_dir(task.design_id))
    assert trace_after[: len(trace_before)] == trace_before
    assert len(trace_after) > len(trace_before)


def test_retry_is_blocked_without_resume(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store, [adapter("REQUIREMENT", StageOutcome.blocked("EDA_UNAVAILABLE", "EDA 未启动"))]
    )
    first = orchestrator.run(task.design_id)
    assert first.overall_status == "BLOCKED"
    again = orchestrator.run(task.design_id)
    assert again.overall_status == "BLOCKED"
    assert len(again.stage("REQUIREMENT").attempts) == 1


# ------------------------------------------------ 6. 产物不可覆盖
def test_artifact_conflict_on_different_sha(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    store.begin_stage(task.design_id, "REQUIREMENT")
    ref = store.add_artifact(
        task.design_id,
        stage="REQUIREMENT",
        attempt=1,
        kind="requirement_ir",
        content={"value": 1},
    )
    with pytest.raises(ArtifactConflict):
        store.add_artifact(
            task.design_id,
            stage="REQUIREMENT",
            attempt=1,
            kind="requirement_ir",
            content={"value": 2},
        )
    loaded = store.load_task(task.design_id)
    assert loaded.artifacts[0].sha256 == ref.sha256
    assert store.verify_artifact(task.design_id, ref.artifact_id)


def test_tampered_artifact_file_fails_stage(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    target = store.artifacts_dir(task.design_id) / "REQUIREMENT" / "1" / "requirement_ir.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"tampered": true}\n', encoding="utf-8")

    orchestrator = DesignOrchestrator(
        store, [adapter("REQUIREMENT", StageOutcome.passed({"value": 1}))]
    )
    result = orchestrator.run(task.design_id)
    assert result.overall_status == "FAILED"
    assert result.stage("REQUIREMENT").status == "FAILED"
    assert result.errors[-1].code == "ARTIFACT_CONFLICT"
    events = read_trace(store.design_dir(task.design_id))
    assert any(event["event_type"] == "EXCEPTION" for event in events)
    assert any(
        event["event_type"] == "STAGE_END" and event["status"] == "FAIL" for event in events
    )


# ------------------------------- 7/8/9. seq、event_id、协议校验与映射
def test_trace_seq_event_id_and_protocol(store: DesignStore) -> None:
    task = run_full_pass(store)
    design_id = task.design_id
    events = read_trace(store.design_dir(design_id))
    assert events
    sequences = [event["seq"] for event in events]
    assert sequences == sorted(sequences)
    assert len(sequences) == len(set(sequences))
    event_ids = {f"{event['run_id']}:{event['seq']}" for event in events}
    assert len(event_ids) == len(events)
    for event in events:
        assert event["run_id"] == design_id
        assert event_errors(event) == []
        assert event["stage_instance_id"] == f"{event['stage'].lower()}-attempt-{event['attempt']}"

    written, last_seq = _trace_progress(store.trace_path(design_id))
    assert task.trace.events_written == written == len(events)
    assert task.trace.last_seq == last_seq == sequences[-1]
    assert task.trace.status == "COMPLETE"

    for stage_key in STAGE_ORDER[:-1]:
        stage = task.stage(stage_key)
        attempt = stage.attempts[0]
        assert attempt.trace_seq_start is not None and attempt.trace_seq_end is not None
        assert attempt.trace_seq_start <= attempt.trace_seq_end


@pytest.mark.parametrize(
    ("outcome", "trace_status"),
    [
        ("PASS", "PASS"),
        ("NEEDS_INPUT", "UNKNOWN"),
        ("BLOCKED", "UNKNOWN"),
        ("UNSUPPORTED", "UNKNOWN"),
        ("VALIDATION_FAILED", "FAIL"),
        ("EXECUTION_FAILED", "FAIL"),
        ("FAILED", "FAIL"),
    ],
)
def test_outcome_to_trace_status_mapping(store: DesignStore, outcome: str, trace_status: str) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    if outcome == "PASS":
        worker: Any = StageOutcome.passed({"requirement": "ok"})
        orchestrator = DesignOrchestrator(store, pass_adapters())
    else:
        worker = StageOutcome.failed(outcome, "TEST_CODE", "测试结果")
        orchestrator = DesignOrchestrator(store, [adapter("REQUIREMENT", worker)])
    result = orchestrator.run(task.design_id)
    assert result.stage("REQUIREMENT").status == outcome
    events = read_trace(store.design_dir(task.design_id))
    end = [
        event
        for event in events
        if event["event_type"] == "STAGE_END" and event["stage"] == "REQUIREMENT"
    ][-1]
    assert end["status"] == trace_status
    assert end["data"]["outcome"] == outcome
    if trace_status == "FAIL":
        assert any(event["event_type"] == "EXCEPTION" for event in events)
    else:
        assert not any(event["event_type"] == "EXCEPTION" for event in events)
    assert trace_status_for(outcome) == trace_status


# ------------------------------------------------ 10. MODIFY_DESIGN 继承
def test_modify_design_inherits_pass_and_appends_modification(store: DesignStore) -> None:
    parent = run_full_pass(store)
    parent_snapshot = parent.to_dict()

    child = store.create_modify_task(parent.design_id, "把截止频率改为 2kHz")
    assert child.task_type == "MODIFY_DESIGN"
    assert child.overall_status == "CREATED"
    for stage_key in STAGE_ORDER[:-1]:
        stage = child.stage(stage_key)
        assert stage.status == "PASS"
        assert stage.attempts == []
    assert child.stage("MODIFICATION").required is True
    assert child.stage("MODIFICATION").status == "PENDING"
    assert len(child.artifacts) == len(parent.artifacts)
    for artifact in child.artifacts:
        assert store.verify_artifact(child.design_id, artifact.artifact_id)

    orchestrator = DesignOrchestrator(
        store,
        [adapter("MODIFICATION", StageOutcome.passed({"change": "cutoff 2kHz"}))],
    )
    result = orchestrator.run(child.design_id)
    assert result.overall_status == "PASS"
    assert result.stage("MODIFICATION").status == "PASS"
    assert result.stage("MODIFICATION").current_attempt == 1
    assert result.stage("MODIFICATION").attempts[0].change_id is None

    assert store.load_task(parent.design_id).to_dict() == parent_snapshot


# --------------------------------- 11. applicable 原因与锁定
def test_applicability_reason_requires_legal_code() -> None:
    with pytest.raises(TaskValidationError):
        ApplicabilityReason(code="SOMETHING_ELSE", detail="x").validate()
    with pytest.raises(TaskValidationError):
        ApplicabilityReason(code="NO_SPICE_MODEL", detail="").validate()


def test_capability_override_without_reason_is_rejected(store: DesignStore) -> None:
    with pytest.raises(TaskValidationError):
        store.create_task(
            "5V RC lowpass",
            capability={"SPICE_SIMULATION": {"required": True, "applicable": False}},
        )


def test_applicability_cannot_change_after_failure(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store,
        [adapter("REQUIREMENT", StageOutcome.failed("VALIDATION_FAILED", "BAD_INPUT", "需求不合法"))],
    )
    result = orchestrator.run(task.design_id)
    assert result.overall_status == "VALIDATION_FAILED"
    with pytest.raises(ApplicabilityLocked):
        store.set_applicability(
            task.design_id,
            "REQUIREMENT",
            False,
            reason={"code": "OUT_OF_VERIFIED_SCOPE", "detail": "事后改判"},
        )


# ------------------------ 12. required 能力缺失 → UNSUPPORTED + 下游 SKIPPED
def test_required_capability_missing_marks_unsupported_without_execution(store: DesignStore) -> None:
    task = store.create_task(
        "5V 1kHz RC lowpass",
        capability={
            "SPICE_SIMULATION": {
                "required": True,
                "applicable": False,
                "reason": {
                    "code": "NO_SPICE_MODEL",
                    "detail": "当前器件没有可用 SPICE 模型",
                },
            }
        },
    )
    orchestrator = DesignOrchestrator(store, pass_adapters(STAGE_ORDER[:4]))
    result = orchestrator.run(task.design_id)
    assert result.overall_status == "UNSUPPORTED"
    assert result.stage("SPICE_SIMULATION").status == "SKIPPED"
    assert result.stage("SPICE_SIMULATION").applicability_reason.code == "NO_SPICE_MODEL"
    for stage_key in STAGE_ORDER[5:]:
        assert result.stage(stage_key).status == "SKIPPED"
    assert result.errors and result.errors[-1].code == "NO_SPICE_MODEL"
    assert all(artifact.produced_by_stage not in STAGE_ORDER[4:] for artifact in result.artifacts)

    events = read_trace(store.design_dir(task.design_id))
    assert not any(
        event["event_type"] == "STAGE_START"
        and event["stage"] == "SPICE_SIMULATION"
        and event["status"] != "RUNNING"
        for event in events
    )
    assert any(
        event["event_type"] == "STAGE_END"
        and event["stage"] == "SPICE_SIMULATION"
        and event["status"] == "SKIPPED"
        for event in events
    )


# ------------------------------------------------ 13. UNKNOWN 不得转 PASS
def test_unknown_never_becomes_pass(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store, [adapter("REQUIREMENT", StageOutcome.needs_input("MISSING_PARAMETER", "缺源阻抗"))]
    )
    orchestrator.run(task.design_id)
    reloaded = store.load_task(task.design_id)
    assert reloaded.overall_status == "NEEDS_INPUT"
    assert reloaded.stage("REQUIREMENT").status == "NEEDS_INPUT"
    current = orchestrator.run(task.design_id)
    assert current.overall_status == "NEEDS_INPUT"


# ------------------------------------------------------ 14. 并发单写入者
def test_concurrent_begin_stage_allows_only_one_running(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    design_id = task.design_id
    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def contender() -> None:
        barrier.wait()
        try:
            store.begin_stage(design_id, "REQUIREMENT")
            with lock:
                results.append("started")
        except StageAlreadyRunning:
            with lock:
                results.append("blocked")

    threads = [threading.Thread(target=contender) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["blocked", "started"]
    loaded = store.load_task(design_id)
    running = [stage for stage in loaded.stages if stage.status == "RUNNING"]
    assert len(running) == 1
    assert loaded.stage("REQUIREMENT").current_attempt == 1
    assert len(loaded.stage("REQUIREMENT").attempts) == 1


# ------------------------------------------------------ 15. 中断恢复
def test_recover_interrupted_marks_execution_failed(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    store.begin_stage(task.design_id, "REQUIREMENT")

    recovered = store.recover_interrupted(task.design_id)
    assert recovered == [task.design_id]
    loaded = store.load_task(task.design_id)
    assert loaded.overall_status == "EXECUTION_FAILED"
    attempt = loaded.stage("REQUIREMENT").attempts[0]
    assert attempt.status == "EXECUTION_FAILED"
    assert attempt.error["code"] == "PROCESS_INTERRUPTED"
    assert loaded.trace.status == "INCOMPLETE"

    orchestrator = DesignOrchestrator(store, pass_adapters())
    result = orchestrator.run(task.design_id)
    assert result.overall_status == "EXECUTION_FAILED"
    assert result.stage("REQUIREMENT").status == "EXECUTION_FAILED"


# ------------------------------------------------------ 16. 幂等提交
def test_idempotency_key_returns_same_design(store: DesignStore) -> None:
    first = store.create_task("5V 1kHz RC lowpass", idempotency_key="req-001")
    second = store.create_task("5V 1kHz RC lowpass", idempotency_key="req-001")
    assert first.design_id == second.design_id
    assert store.list_tasks() == [first.design_id]
    assert store.lookup_idempotency("req-001") == first.design_id

    parent = run_full_pass(store)
    modify_one = store.create_modify_task(parent.design_id, "改成 2kHz", idempotency_key="mod-001")
    modify_two = store.create_modify_task(parent.design_id, "改成 2kHz", idempotency_key="mod-001")
    assert modify_one.design_id == modify_two.design_id


# ------------------------------------------- 17. 仅 PASS 才登记成功产物
def test_needs_input_does_not_register_artifact(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store,
        [adapter("REQUIREMENT", StageOutcome(
            status="NEEDS_INPUT",
            outputs={"should": "not persist"},
            error={"code": "MISSING_PARAMETER", "message": "缺参数"},
        ))],
    )
    result = orchestrator.run(task.design_id)
    assert result.artifacts == []
    assert not (store.artifacts_dir(task.design_id) / "REQUIREMENT" / "1" / "requirement_ir.json").exists()


# ------------------------------------------- 18. 失败阶段不能再次启动
def test_terminal_stage_cannot_restart(store: DesignStore) -> None:
    task = store.create_task("5V 1kHz RC lowpass")
    orchestrator = DesignOrchestrator(
        store, [adapter("REQUIREMENT", StageOutcome.failed("VALIDATION_FAILED", "BAD", "bad"))]
    )
    orchestrator.run(task.design_id)
    with pytest.raises(StageTerminal):
        store.begin_stage(task.design_id, "REQUIREMENT")


# ------------------------------------------- 19. 需求与偏好不可静默改写
def test_requirement_hash_mismatch_rejected(store: DesignStore) -> None:
    payload = DesignTask.new("5V 1kHz RC lowpass").to_dict()
    payload["requirement"]["text"] = "5V 2kHz RC lowpass"
    with pytest.raises(TaskValidationError):
        DesignTask.from_dict(payload)


def test_preferences_hash_mismatch_rejected() -> None:
    spec = PreferenceSpec.create()
    payload = DesignTask.new("5V 1kHz RC lowpass").to_dict()
    payload["preferences"]["weights"] = {"cost": 1.0}
    payload["preferences"]["preferences_hash"] = spec.preferences_hash
    with pytest.raises(TaskValidationError):
        DesignTask.from_dict(payload)
