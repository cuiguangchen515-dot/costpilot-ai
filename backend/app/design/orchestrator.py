"""P0-MVP.2 统一设计编排器。

职责：
- 按契约固定阶段顺序执行，强制依赖与单 RUNNING 约束；
- 复用既有 ``TraceRecorder`` / ``TracedOrchestrator``，不新建事件系统；
- 把每个阶段的精确结果写入 ``task.json`` 与 Trace；
- 重试生成新 attempt，已完成 attempt 不可修改；
- ``applicable=false`` 的 required 阶段使任务 ``UNSUPPORTED`` 并跳过下游。

编排器只调用适配器，不实现任何电路设计算法。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from ..observability import TracedOrchestrator, TraceRecorder
from .adapters.base import StageAdapter, StageContext, StageOutcome, normalize_outcome
from .models import (
    CAPABILITY_MATRIX_VERSION,
    CONTRACT_VERSION,
    FAILED_STATUSES,
    RETRYABLE_STATUSES,
    STAGE_ARTIFACT_KIND,
    STAGE_ORDER,
    TERMINAL_TASK_STATUSES,
    DesignTask,
    TaskValidationError,
    trace_status_for,
)
from .store import ArtifactConflict, DesignError, DesignStore

EXCEPTION_TYPE_BY_STATUS = {
    "VALIDATION_FAILED": "ValidationFailed",
    "EXECUTION_FAILED": "ExecutionFailed",
    "FAILED": "StageFailed",
}


class MissingAdapter(DesignError):
    """required 阶段没有注册适配器，属于编排配置错误。"""


def _read_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if text:
                events.append(json.loads(text))
    return events


def _trace_progress(path: Path) -> tuple[int, int]:
    """返回 (events_written, last_seq)，用于恢复 TraceRecorder 的 seq。"""
    events = _read_events(path)
    last_seq = 0
    for event in events:
        seq = event.get("seq")
        if isinstance(seq, int):
            last_seq = max(last_seq, seq)
    return len(events), last_seq


class DesignOrchestrator:
    """单任务单写入者的阶段驱动器。"""

    def __init__(self, store: DesignStore, adapters: Iterable[StageAdapter] | None = None):
        self.store = store
        self.adapters: dict[str, StageAdapter] = {}
        for adapter in adapters or []:
            self.register(adapter)

    def register(self, adapter: StageAdapter) -> None:
        if adapter.stage_key not in STAGE_ORDER:
            raise TaskValidationError(f"adapter stage_key unknown: {adapter.stage_key!r}")
        self.adapters[adapter.stage_key] = adapter

    # ------------------------------------------------------------- 主循环
    def run(
        self,
        design_id: str,
        *,
        supplied_input: dict[str, Any] | None = None,
        retry: bool = False,
    ) -> DesignTask:
        """从第一个未完成的阶段继续执行，直到终态或需要外部输入。"""
        supplied = dict(supplied_input or {})
        task = self.store.load_task(design_id)
        if task.overall_status in TERMINAL_TASK_STATUSES:
            if task.overall_status != "UNSUPPORTED":
                return task
            if not any(
                stage.required and stage.status == "PENDING" for stage in task.stages
            ):
                return task

        for stage_key in STAGE_ORDER:
            task = self.store.load_task(design_id)
            stage = task.stage(stage_key)

            if stage.status == "PASS":
                continue

            if not stage.applicable:
                if stage.required:
                    self._mark_unsupported(design_id, stage_key)
                    break
                continue

            if stage.status == "SKIPPED":
                continue
            if stage.status == "UNSUPPORTED":
                break
            if stage.status in FAILED_STATUSES:
                break
            if stage.status in RETRYABLE_STATUSES and not retry:
                break
            if stage.status == "RUNNING":
                break

            index = STAGE_ORDER.index(stage_key)
            unmet = [
                item.stage_key
                for item in task.stages[:index]
                if item.required and item.status != "PASS"
            ]
            if unmet:
                break

            adapter = self.adapters.get(stage_key)
            if adapter is None:
                raise MissingAdapter(f"no adapter registered for stage {stage_key}")

            self._run_stage(design_id, stage_key, adapter, supplied)
            task = self.store.load_task(design_id)
            if task.overall_status in RETRYABLE_STATUSES:
                break
            if task.overall_status in FAILED_STATUSES:
                break

        return self.store.load_task(design_id)

    def resume(
        self,
        design_id: str,
        *,
        supplied_input: dict[str, Any] | None = None,
    ) -> DesignTask:
        """用户补充输入后，以新 attempt 继续 NEEDS_INPUT/BLOCKED 的阶段。"""
        return self.run(design_id, supplied_input=supplied_input, retry=True)

    def recover(self, design_id: str | None = None) -> list[str]:
        return self.store.recover_interrupted(design_id)

    # ------------------------------------------------------------- 单阶段
    def _run_stage(
        self,
        design_id: str,
        stage_key: str,
        adapter: StageAdapter,
        supplied_input: dict[str, Any],
    ) -> None:
        task = self.store.load_task(design_id)
        stage = task.stage(stage_key)
        attempt = stage.attempts[-1].attempt + 1 if stage.attempts else 1
        index = STAGE_ORDER.index(stage_key)
        prior_stages = set(STAGE_ORDER[:index])
        input_refs = [
            artifact.artifact_id
            for artifact in task.artifacts
            if artifact.produced_by_stage in prior_stages
        ]
        prior_artifacts = [
            artifact for artifact in task.artifacts if artifact.produced_by_stage in prior_stages
        ]

        task = self.store.begin_stage(
            design_id, stage_key, attempt=attempt, input_refs=input_refs
        )
        stage = task.stage(stage_key)

        recorder = self._open_recorder(design_id)
        seq_before = recorder.seq
        start_data = self._event_data(
            task,
            stage_key,
            outcome="RUNNING",
            input_refs=input_refs,
            output_refs=[],
            evidence_refs=[],
            error=None,
        )
        context = StageContext(
            task=task,
            stage_key=stage_key,
            attempt=attempt,
            input_refs=list(input_refs),
            prior_artifacts=prior_artifacts,
            supplied_input=supplied_input,
            design_dir=self.store.design_dir(design_id),
            store=self.store,
        )
        holder: dict[str, Any] = {}

        def worker(scope: Any) -> dict[str, Any]:
            try:
                outcome = normalize_outcome(adapter.run(context))
                outcome.validate()
            except Exception as exc:  # noqa: BLE001 - 适配器异常必须落成阶段失败
                outcome = StageOutcome(
                    status="EXECUTION_FAILED",
                    error={
                        "code": "ADAPTER_EXCEPTION",
                        "message": f"{type(exc).__name__}: {exc}",
                        "detail_ref": None,
                    },
                )
            holder["outcome"] = outcome

            output_refs: list[str] = []
            if outcome.outputs is not None and outcome.status == "PASS":
                try:
                    ref = self.store.add_artifact(
                        design_id,
                        stage=stage_key,
                        attempt=attempt,
                        kind=STAGE_ARTIFACT_KIND[stage_key],
                        content=outcome.outputs,
                        external_locator=outcome.outputs.get("external_locator")
                        if isinstance(outcome.outputs, dict)
                        else None,
                    )
                    output_refs.append(ref.artifact_id)
                    step = scope.step(
                        "write_output",
                        data={
                            "artifact_id": ref.artifact_id,
                            "path": ref.path,
                            "sha256": ref.sha256,
                        },
                    )
                    step.mark_terminal("PASS")
                except ArtifactConflict as exc:
                    outcome = StageOutcome(
                        status="FAILED",
                        error={"code": "ARTIFACT_CONFLICT", "message": str(exc), "detail_ref": None},
                    )
                    holder["outcome"] = outcome
                except Exception as exc:  # noqa: BLE001 - 产物写入失败必须保留失败证据
                    outcome = StageOutcome(
                        status="EXECUTION_FAILED",
                        error={
                            "code": "ARTIFACT_WRITE_FAILED",
                            "message": f"{type(exc).__name__}: {exc}",
                            "detail_ref": None,
                        },
                    )
                    holder["outcome"] = outcome
            holder["output_refs"] = output_refs

            end_data = self._event_data(
                task,
                stage_key,
                outcome=outcome.status,
                input_refs=input_refs,
                output_refs=output_refs,
                evidence_refs=outcome.evidence_refs,
                error=outcome.error,
            )
            if outcome.status in FAILED_STATUSES:
                scope.exception(
                    EXCEPTION_TYPE_BY_STATUS[outcome.status],
                    str((outcome.error or {}).get("message", "stage failed")),
                    data=end_data,
                )
            return {"status": trace_status_for(outcome.status), "data": end_data}

        traced = TracedOrchestrator(recorder)
        result = traced.run_stage(stage_key, worker, attempt=attempt, data=start_data)
        seq_after = recorder.seq
        recorder.close()

        outcome = holder.get("outcome")
        if not isinstance(outcome, StageOutcome):
            outcome = StageOutcome(
                status="EXECUTION_FAILED",
                error={
                    "code": "NO_OUTCOME",
                    "message": "adapter produced no stage outcome",
                    "detail_ref": None,
                },
            )
        if result.status == "FAIL" and outcome.status not in FAILED_STATUSES:
            outcome = StageOutcome(
                status="FAILED",
                error={
                    "code": "STAGE_WRAPPER_FAILED",
                    "message": result.error or "stage wrapper failed",
                    "detail_ref": None,
                },
            )
        output_refs = list(holder.get("output_refs") or [])

        self.store.finish_stage(
            design_id,
            stage_key,
            attempt,
            outcome.status,
            trace_status=result.status,
            trace_seq_start=seq_before + 1 if seq_after > seq_before else None,
            trace_seq_end=seq_after or None,
            input_refs=input_refs,
            output_refs=output_refs,
            evidence_refs=outcome.evidence_refs,
            error=outcome.error,
            change_id=outcome.change_id,
            trace_file_status=recorder.trace_status,
            trace_events_written=recorder.events_written,
            trace_last_seq=recorder.seq,
        )

        if outcome.status == "UNSUPPORTED":
            self._skip_downstream(design_id, stage_key, outcome.error or {})

    # --------------------------------------------------------- 能力缺失
    def _mark_unsupported(self, design_id: str, stage_key: str) -> None:
        task = self.store.load_task(design_id)
        stage = task.stage(stage_key)
        reason = stage.applicability_reason
        if reason is None:
            return

        index = STAGE_ORDER.index(stage_key)
        pending_downstream = [
            item for item in task.stages[index + 1 :] if item.status == "PENDING"
        ]
        targets = [stage] + pending_downstream
        already_traced = {
            event.get("stage")
            for event in _read_events(self.store.trace_path(design_id))
            if event.get("event_type") == "STAGE_END" and event.get("status") == "SKIPPED"
        }
        targets = [item for item in targets if item.stage_key not in already_traced]

        trace_args: dict[str, Any] = {}
        if targets:
            recorder = self._open_recorder(design_id)
            for item in targets:
                start_data = self._event_data(
                    task,
                    item.stage_key,
                    outcome="RUNNING",
                    input_refs=[],
                    output_refs=[],
                    evidence_refs=[],
                    error=None,
                )
                scope = recorder.start_stage(
                    item.stage_key, attempt=max(item.current_attempt, 1), data=start_data
                )
                end_data = self._event_data(
                    task,
                    item.stage_key,
                    outcome="SKIPPED",
                    input_refs=[],
                    output_refs=[],
                    evidence_refs=[reason.evidence_ref] if reason.evidence_ref else [],
                    error={
                        "code": reason.code,
                        "message": reason.detail,
                        "detail_ref": reason.evidence_ref,
                    },
                )
                end_data["applicability_reason"] = reason.to_dict()
                scope.end("SKIPPED", data=end_data)
            recorder.close()
            trace_args = {
                "trace_file_status": recorder.trace_status,
                "trace_events_written": recorder.events_written,
                "trace_last_seq": recorder.seq,
            }
        self.store.mark_unsupported(design_id, stage_key, **trace_args)

    def _skip_downstream(self, design_id: str, stage_key: str, error: dict[str, Any]) -> None:
        task = self.store.load_task(design_id)
        index = STAGE_ORDER.index(stage_key)
        pending = [
            item
            for item in task.stages[index + 1 :]
            if item.status == "PENDING" and item.applicable
        ]
        if pending:
            recorder = self._open_recorder(design_id)
            for item in pending:
                start_data = self._event_data(
                    task,
                    item.stage_key,
                    outcome="RUNNING",
                    input_refs=[],
                    output_refs=[],
                    evidence_refs=[],
                    error=None,
                )
                scope = recorder.start_stage(item.stage_key, attempt=1, data=start_data)
                end_data = self._event_data(
                    task,
                    item.stage_key,
                    outcome="SKIPPED",
                    input_refs=[],
                    output_refs=[],
                    evidence_refs=[],
                    error={
                        "code": str(error.get("code", "OUT_OF_VERIFIED_SCOPE")),
                        "message": str(error.get("message", "upstream stage UNSUPPORTED")),
                        "detail_ref": error.get("detail_ref"),
                    },
                )
                scope.end("SKIPPED", data=end_data)
            recorder.close()
            self.store.skip_downstream(
                design_id,
                stage_key,
                reason_code=str(error.get("code", "OUT_OF_VERIFIED_SCOPE")),
                reason_detail=str(error.get("message", "upstream stage UNSUPPORTED")),
                trace_file_status=recorder.trace_status,
                trace_events_written=recorder.events_written,
                trace_last_seq=recorder.seq,
            )
        else:
            self.store.skip_downstream(
                design_id,
                stage_key,
                reason_code=str(error.get("code", "OUT_OF_VERIFIED_SCOPE")),
                reason_detail=str(error.get("message", "upstream stage UNSUPPORTED")),
            )

    # --------------------------------------------------------- 辅助
    def _open_recorder(self, design_id: str) -> TraceRecorder:
        recorder = TraceRecorder(
            run_id=design_id,
            run_root=self.store.design_dir(design_id),
            fsync=self.store.fsync,
        )
        events, last_seq = _trace_progress(self.store.trace_path(design_id))
        # 冻结的 M4 TraceRecorder 没有公开 resume 接口；这里恢复内部计数，
        # 保证同一 design_id 下 seq 单调、event_id 唯一。
        recorder._seq = last_seq  # noqa: SLF001 - 受控恢复，见上
        recorder._events_written = events  # noqa: SLF001
        return recorder

    @staticmethod
    def _event_data(
        task: DesignTask,
        stage_key: str,
        *,
        outcome: str,
        input_refs: list[str],
        output_refs: list[str],
        evidence_refs: list[str],
        error: dict[str, Any] | None,
    ) -> dict[str, Any]:
        return {
            "contract_version": CONTRACT_VERSION,
            "capability_matrix_version": CAPABILITY_MATRIX_VERSION,
            "design_id": task.design_id,
            "stage_key": stage_key,
            "outcome": outcome,
            "requirement_hash": task.requirement.text_sha256,
            "preferences_hash": task.preferences.preferences_hash,
            "input_refs": list(input_refs),
            "output_refs": list(output_refs),
            "evidence_refs": list(evidence_refs),
            "error": dict(error) if error else None,
        }


__all__ = ["DesignOrchestrator", "MissingAdapter"]
