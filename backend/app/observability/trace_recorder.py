"""M4.0 单写入者 TraceRecorder。

职责：
- 分配唯一且单调递增的 ``seq``（调用方不得自行生成）；
- 追加写入 JSONL，单条事件完整写入后 flush，可选 fsync；
- 串行化并发写入；
- Trace 写入失败时降级为 ``trace_status=INCOMPLETE``，不改变电气结果；
- 提供阶段实例、span、attempt 的结构化记录辅助。

本模块不做审计计算（见 ``audit.py``），也不执行任何 EDA 操作。
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .events import (
    SCHEMA_VERSION,
    TERMINAL_STATUSES,
    TraceValidationError,
    TraceWriteError,
    event_errors,
    terminal_reason_for,
)

DEFAULT_TRACE_FILENAME = "execution_trace.jsonl"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_span_id() -> str:
    return f"span-{uuid.uuid4().hex}"


def stage_instance_id(stage: str, attempt: int) -> str:
    return f"{stage.lower()}-attempt-{attempt}"


@dataclass
class TraceRecorder:
    run_id: str
    run_root: Path
    trace_path: Path | None = None
    fsync: bool = False
    clock: Callable[[], str] = _utc_now
    fail_open: bool = True
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _seq: int = field(default=0, init=False)
    _events_written: int = field(default=0, init=False)
    _write_errors: list[str] = field(default_factory=list, init=False)
    _handle: Any = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self.run_root = Path(self.run_root)
        if self.trace_path is None:
            self.trace_path = self.run_root / DEFAULT_TRACE_FILENAME
        else:
            self.trace_path = Path(self.trace_path)

    # ------------------------------------------------------------------ 状态
    @property
    def trace_status(self) -> str:
        if self._write_errors:
            return "INCOMPLETE"
        if self._events_written == 0:
            return "NOT_STARTED"
        return "COMPLETE"

    @property
    def seq(self) -> int:
        return self._seq

    @property
    def events_written(self) -> int:
        return self._events_written

    @property
    def write_errors(self) -> list[str]:
        return list(self._write_errors)

    def finalize(self) -> str:
        self.close()
        return self.trace_status

    def close(self) -> None:
        with self._lock:
            if self._handle is not None:
                try:
                    self._handle.close()
                finally:
                    self._handle = None

    def __enter__(self) -> "TraceRecorder":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
        self.close()
        return False

    def manifest_fragment(self) -> dict[str, Any]:
        assert self.trace_path is not None
        try:
            relative = self.trace_path.resolve().relative_to(self.run_root.resolve()).as_posix()
        except ValueError:
            relative = self.trace_path.name
        return {
            "run_id": self.run_id,
            "trace_path": relative,
            "trace_status": self.trace_status,
            "events_written": self._events_written,
            "last_seq": self._seq,
            "fsync": self.fsync,
            "write_errors": self.write_errors,
        }

    # ------------------------------------------------------------------ 写入
    def emit(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """校验并追加一条事件。IO 失败时降级并返回 None。"""
        if "seq" in event:
            raise TraceValidationError("caller must not assign seq; the writer owns seq")
        prepared = dict(event)
        prepared.setdefault("schema_version", SCHEMA_VERSION)
        prepared.setdefault("run_id", self.run_id)
        prepared.setdefault("ts", self.clock())
        prepared.setdefault("data", {})

        with self._lock:
            prepared["seq"] = self._seq + 1
            errors = event_errors(prepared)
            if errors:
                raise TraceValidationError("; ".join(errors))
            line = json.dumps(prepared, ensure_ascii=False) + "\n"
            try:
                if self._handle is None:
                    self.trace_path.parent.mkdir(parents=True, exist_ok=True)
                    self._handle = self.trace_path.open("a", encoding="utf-8", newline="\n")
                self._handle.write(line)
                self._handle.flush()
                if self.fsync:
                    os.fsync(self._handle.fileno())
            except OSError as exc:
                message = f"{type(exc).__name__}: {exc}"
                self._write_errors.append(message)
                if self._handle is not None:
                    try:
                        self._handle.close()
                    finally:
                        self._handle = None
                if not self.fail_open:
                    raise TraceWriteError(message) from exc
                return None
            self._seq += 1
            self._events_written += 1
            return prepared

    # -------------------------------------------------------------- 阶段辅助
    def start_stage(
        self,
        stage: str,
        attempt: int = 1,
        *,
        data: dict[str, Any] | None = None,
        instance_id: str | None = None,
        span_id: str | None = None,
        auto_start: bool = True,
    ) -> "StageScope":
        scope = StageScope(
            recorder=self,
            stage=stage,
            attempt=attempt,
            instance_id=instance_id or stage_instance_id(stage, attempt),
            span_id=span_id or _new_span_id(),
            data=data,
        )
        if auto_start:
            scope.start()
        return scope

    def standalone_skipped(
        self,
        stage: str,
        attempt: int = 1,
        *,
        reason: str = "skipped without start",
        data: dict[str, Any] | None = None,
        span_id: str | None = None,
    ) -> dict[str, Any] | None:
        """R3 1.2/1.3：允许没有 STAGE_START 的跳过记录，但必须自带实例、attempt、span。"""
        payload = dict(data or {})
        payload.setdefault("skip_reason", reason)
        return self.emit(
            {
                "event_type": "STAGE_END",
                "status": "SKIPPED",
                "stage": stage,
                "stage_instance_id": f"{stage_instance_id(stage, attempt)}-skipped",
                "attempt": attempt,
                "span_id": span_id or _new_span_id(),
                "ended_at": self.clock(),
                "terminal_reason": terminal_reason_for("SKIPPED"),
                "data": payload,
            }
        )

    # ------------------------------------------------------------- EDA 证据
    def attach_eda_calls(
        self,
        stage_scope: "StageScope",
        calls: list[dict[str, Any]],
        *,
        step_name: str = "eda_calls",
    ) -> "StepScope":
        """把 EDA 调用证据作为阶段内一个步骤记录。"""
        step = stage_scope.step(step_name, data={"eda_calls": calls})
        step.mark_terminal("PASS")
        return step


class StageScope:
    """一个阶段实例的根 span 及其生命周期。"""

    def __init__(
        self,
        recorder: TraceRecorder,
        stage: str,
        attempt: int,
        instance_id: str,
        span_id: str,
        data: dict[str, Any] | None = None,
    ):
        self.recorder = recorder
        self.stage = stage
        self.attempt = attempt
        self.instance_id = instance_id
        self.span_id = span_id
        self.data = dict(data or {})
        self.started_at: str | None = None
        self.ended_at: str | None = None
        self.status: str | None = None
        self._started = False
        self._ended = False
        self._spans: set[str] = {span_id}

    def __enter__(self) -> "StageScope":
        if not self._started:
            self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
        if exc_type is not None and not self._ended:
            self.exception(exc_type.__name__, str(exc))
            self.end("FAIL")
        elif not self._ended:
            self.end("PASS")
        return False

    def start(self) -> dict[str, Any] | None:
        if self._started:
            raise TraceValidationError(f"stage {self.instance_id} already started")
        self.started_at = self.recorder.clock()
        self._started = True
        event = self.recorder.emit(
            {
                "event_type": "STAGE_START",
                "status": "RUNNING",
                "stage": self.stage,
                "stage_instance_id": self.instance_id,
                "attempt": self.attempt,
                "span_id": self.span_id,
                "started_at": self.started_at,
                "data": dict(self.data),
            }
        )
        return event

    def _register_span(self, span_id: str) -> None:
        if span_id in self._spans:
            raise TraceValidationError(
                f"duplicate span_id within stage instance {self.instance_id}: {span_id}"
            )
        self._spans.add(span_id)

    def step(
        self,
        name: str,
        *,
        parent_span_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> "StepScope":
        span_id = _new_span_id()
        self._register_span(span_id)
        return StepScope(
            recorder=self.recorder,
            stage=self.stage,
            instance_id=self.instance_id,
            attempt=self.attempt,
            name=name,
            span_id=span_id,
            parent_span_id=parent_span_id or self.span_id,
            data=data,
        )

    def exception(
        self,
        exception_type: str,
        error: str,
        *,
        parent_span_id: str | None = None,
        span_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        target_span = span_id or _new_span_id()
        if target_span not in self._spans:
            self._register_span(target_span)
        return self.recorder.emit(
            {
                "event_type": "EXCEPTION",
                "status": "FAIL",
                "stage": self.stage,
                "stage_instance_id": self.instance_id,
                "attempt": self.attempt,
                "span_id": target_span,
                "parent_span_id": parent_span_id or self.span_id,
                "ended_at": self.recorder.clock(),
                "terminal_reason": "EXCEPTION",
                "exception_type": exception_type,
                "error": error,
                "data": dict(data or {}),
            }
        )

    def end(
        self,
        status: str,
        *,
        data: dict[str, Any] | None = None,
        ended_at: str | None = None,
    ) -> dict[str, Any] | None:
        if status not in TERMINAL_STATUSES:
            raise TraceValidationError(f"invalid terminal status for STAGE_END: {status!r}")
        if not self._started:
            raise TraceValidationError(f"stage {self.instance_id} has not started")
        if self._ended:
            raise TraceValidationError(f"stage {self.instance_id} already ended")
        self.status = status
        self.ended_at = ended_at or self.recorder.clock()
        merged = dict(self.data)
        merged.update(data or {})
        self._ended = True
        return self.recorder.emit(
            {
                "event_type": "STAGE_END",
                "status": status,
                "stage": self.stage,
                "stage_instance_id": self.instance_id,
                "attempt": self.attempt,
                "span_id": self.span_id,
                "ended_at": self.ended_at,
                "terminal_reason": terminal_reason_for(status),
                "data": merged,
            }
        )

    @property
    def ended(self) -> bool:
        return self._ended


class StepScope:
    """阶段内步骤。``finish`` 只能调用一次。"""

    def __init__(
        self,
        recorder: TraceRecorder,
        stage: str,
        instance_id: str,
        attempt: int,
        name: str,
        span_id: str,
        parent_span_id: str | None,
        data: dict[str, Any] | None = None,
    ):
        self.recorder = recorder
        self.stage = stage
        self.instance_id = instance_id
        self.attempt = attempt
        self.name = name
        self.span_id = span_id
        self.parent_span_id = parent_span_id
        self.data = dict(data or {})
        self.started_at: str | None = None
        self.status: str | None = None
        self._finished = False

    def __enter__(self) -> "StepScope":
        self.started_at = self.recorder.clock()
        self.recorder.emit(
            {
                "event_type": "STEP",
                "status": "RUNNING",
                "stage": self.stage,
                "stage_instance_id": self.instance_id,
                "attempt": self.attempt,
                "span_id": self.span_id,
                "parent_span_id": self.parent_span_id,
                "started_at": self.started_at,
                "step": self.name,
                "data": dict(self.data),
            }
        )
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:  # noqa: ANN001
        if exc_type is not None and not self._finished:
            self.finish("FAIL", data={"error": f"{exc_type.__name__}: {exc}"})
        elif not self._finished:
            self.finish("PASS")
        return False

    def mark_terminal(self, status: str, data: dict[str, Any] | None = None) -> "StepScope":
        """用于不经过上下文管理器的手动步骤；先补一条 RUNNING 再收口。"""
        if self.started_at is None:
            self.__enter__()
        self.finish(status, data=data)
        return self

    def finish(
        self,
        status: str,
        *,
        data: dict[str, Any] | None = None,
        ended_at: str | None = None,
    ) -> dict[str, Any] | None:
        if self._finished:
            raise TraceValidationError(f"step {self.name} already finished")
        if status not in ("PASS", "FAIL", "UNKNOWN", "SKIPPED"):
            raise TraceValidationError(f"invalid terminal status for STEP: {status!r}")
        if self.started_at is None:
            self.__enter__()
        merged = dict(self.data)
        merged.update(data or {})
        self.status = status
        self._finished = True
        return self.recorder.emit(
            {
                "event_type": "STEP",
                "status": status,
                "stage": self.stage,
                "stage_instance_id": self.instance_id,
                "attempt": self.attempt,
                "span_id": self.span_id,
                "parent_span_id": self.parent_span_id,
                "started_at": self.started_at,
                "ended_at": ended_at or self.recorder.clock(),
                "step": self.name,
                "data": merged,
            }
        )


__all__ = [
    "DEFAULT_TRACE_FILENAME",
    "StageScope",
    "StepScope",
    "TraceRecorder",
    "stage_instance_id",
]
