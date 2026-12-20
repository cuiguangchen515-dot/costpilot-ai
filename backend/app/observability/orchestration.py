"""把 TraceRecorder 接入既有 S0–S9 编排的薄适配层。

M4.0 不重写 M3.4：真实运行时由调用方把每个阶段的执行函数交给
``TracedOrchestrator.run_stage``；本阶段验收只允许回放/模拟，因此同时提供
``record_stage_outcome`` 把已记录的结果写成符合协议的事件序列。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .trace_recorder import StageScope, TraceRecorder


@dataclass
class StageResult:
    stage: str
    attempt: int
    status: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "attempt": self.attempt,
            "status": self.status,
            "data": self.data,
            "error": self.error,
        }


def record_stage_outcome(
    recorder: TraceRecorder,
    stage: str,
    status: str,
    *,
    attempt: int = 1,
    steps: list[dict[str, Any]] | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """记录一个已经完成的阶段（用于回放/测试，不执行任何真实操作）。"""
    scope = recorder.start_stage(stage, attempt, data=data)
    for spec in steps or []:
        step = scope.step(spec.get("step", "work"), data=spec.get("data"))
        step.mark_terminal(spec.get("status", "PASS"))
    scope.end(status)
    return {"stage": stage, "attempt": attempt, "status": status, "instance": scope.instance_id}


class TracedOrchestrator:
    """阶段执行包装器：任何异常都会落成 EXCEPTION + STAGE_END(FAIL) 后继续上报。"""

    def __init__(self, recorder: TraceRecorder):
        self.recorder = recorder
        self.results: list[StageResult] = []

    def run_stage(
        self,
        stage: str,
        worker: Callable[[StageScope], dict[str, Any] | str | None],
        *,
        attempt: int = 1,
        data: dict[str, Any] | None = None,
    ) -> StageResult:
        scope = self.recorder.start_stage(stage, attempt, data=data)
        try:
            outcome = worker(scope)
        except Exception as exc:  # noqa: BLE001 - 阶段失败必须被记录后继续
            scope.exception(type(exc).__name__, str(exc))
            scope.end("FAIL", data={"error": f"{type(exc).__name__}: {exc}"})
            result = StageResult(
                stage=stage,
                attempt=attempt,
                status="FAIL",
                data={"error": f"{type(exc).__name__}: {exc}"},
                error=f"{type(exc).__name__}: {exc}",
            )
            self.results.append(result)
            return result

        if isinstance(outcome, str):
            status, payload = outcome, {}
        elif outcome is None:
            status, payload = "PASS", {}
        else:
            status = str(outcome.get("status", "PASS"))
            payload = dict(outcome.get("data") or {})
        scope.end(status, data=payload)
        result = StageResult(stage=stage, attempt=attempt, status=status, data=payload)
        self.results.append(result)
        return result

    def run_sequence(
        self,
        stages: list[tuple[str, Callable[[StageScope], dict[str, Any] | str | None]]],
        *,
        continue_on: tuple[str, ...] = ("PASS", "UNKNOWN", "SKIPPED"),
    ) -> list[StageResult]:
        results: list[StageResult] = []
        for stage, worker in stages:
            result = self.run_stage(stage, worker)
            results.append(result)
            if result.status not in continue_on:
                break
        return results


__all__ = ["StageResult", "TracedOrchestrator", "record_stage_outcome"]
