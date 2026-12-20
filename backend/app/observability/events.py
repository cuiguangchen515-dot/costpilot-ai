"""M4.0 Trace 事件模型与严格校验。

依据 docs/eda_m4_0_r2_trace_design.md 与 docs/eda_m4_0_r3_trace_design.md：

- 事件类型只有 STAGE_START / STEP / STAGE_END / EXCEPTION；
- status 与 event_type 必须严格匹配（STAGE_START 只允许 RUNNING）；
- STAGE_END 的 status 与 terminal_reason 只允许四组冻结映射；
- 所有阶段事件必须携带 stage / stage_instance_id / attempt / span_id；
- 调用方不得自行生成 seq，seq 由写入端分配。

本模块只做数据定义与校验，不做文件写入。
"""
from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "M4.0.3"

EVENT_TYPES = ("STAGE_START", "STEP", "STAGE_END", "EXCEPTION")

STATUSES = ("RUNNING", "PASS", "FAIL", "UNKNOWN", "SKIPPED")

ALLOWED_STATUS_BY_EVENT: dict[str, frozenset[str]] = {
    "STAGE_START": frozenset({"RUNNING"}),
    "STEP": frozenset({"RUNNING", "PASS", "FAIL", "UNKNOWN", "SKIPPED"}),
    "STAGE_END": frozenset({"PASS", "FAIL", "UNKNOWN", "SKIPPED"}),
    "EXCEPTION": frozenset({"FAIL"}),
}

# R3 第 2 节：冻结映射，不允许其他组合。
TERMINAL_REASON_BY_STATUS: dict[str, str] = {
    "PASS": "NORMAL",
    "FAIL": "EXCEPTION",
    "UNKNOWN": "NORMAL",
    "SKIPPED": "SKIPPED",
}

TERMINAL_STATUSES = frozenset(TERMINAL_REASON_BY_STATUS)

COMMON_REQUIRED_FIELDS = (
    "schema_version",
    "run_id",
    "seq",
    "ts",
    "event_type",
    "status",
    "stage",
    "stage_instance_id",
    "attempt",
    "span_id",
)


class TraceValidationError(ValueError):
    """事件不符合 M4.0 协议。属于编程错误，不应被静默忽略。"""


class TraceWriteError(RuntimeError):
    """Trace 持久化失败。默认降级为 trace_status=INCOMPLETE。"""


def event_errors(event: dict[str, Any]) -> list[str]:
    """返回事件的全部协议错误；空列表表示合法。"""
    errors: list[str] = []
    if not isinstance(event, dict):
        return ["event must be a JSON object"]

    for field in COMMON_REQUIRED_FIELDS:
        if field not in event or event.get(field) in (None, ""):
            errors.append(f"missing required field: {field}")

    event_type = event.get("event_type")
    if event_type not in EVENT_TYPES:
        errors.append(f"unknown event_type: {event_type!r}")
        return errors

    status = event.get("status")
    allowed = ALLOWED_STATUS_BY_EVENT[event_type]
    if status not in allowed:
        errors.append(
            f"status {status!r} is not allowed for {event_type}; allowed={sorted(allowed)}"
        )

    attempt = event.get("attempt")
    if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
        errors.append(f"attempt must be a positive integer, got {attempt!r}")

    seq = event.get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        errors.append(f"seq must be a positive integer, got {seq!r}")

    for field in ("stage", "stage_instance_id", "span_id"):
        value = event.get(field)
        if value is not None and not isinstance(value, str):
            errors.append(f"{field} must be a string, got {type(value).__name__}")

    if event_type == "STAGE_START":
        if not event.get("started_at"):
            errors.append("STAGE_START requires started_at")
        if event.get("ended_at"):
            errors.append("STAGE_START must not carry ended_at")
        if event.get("terminal_reason"):
            errors.append("STAGE_START must not carry terminal_reason")

    elif event_type == "STEP":
        if not event.get("step"):
            errors.append("STEP requires step")
        if not event.get("started_at"):
            errors.append("STEP requires started_at")
        if status == "RUNNING":
            if event.get("ended_at"):
                errors.append("running STEP must not carry ended_at")
        elif not event.get("ended_at"):
            errors.append("terminal STEP requires ended_at")

    elif event_type == "STAGE_END":
        if event.get("started_at"):
            errors.append("STAGE_END must not carry started_at")
        if not event.get("ended_at"):
            errors.append("STAGE_END requires ended_at")
        expected_reason = TERMINAL_REASON_BY_STATUS.get(str(status))
        reason = event.get("terminal_reason")
        if expected_reason is None:
            errors.append(f"no terminal_reason mapping for status {status!r}")
        elif reason != expected_reason:
            errors.append(
                f"status {status!r} must pair with terminal_reason {expected_reason!r}, got {reason!r}"
            )

    elif event_type == "EXCEPTION":
        if event.get("started_at"):
            errors.append("EXCEPTION must not carry started_at")
        if not event.get("ended_at"):
            errors.append("EXCEPTION requires ended_at")
        if not event.get("exception_type"):
            errors.append("EXCEPTION requires exception_type")
        if not event.get("error"):
            errors.append("EXCEPTION requires error")
        if event.get("terminal_reason") not in (None, "EXCEPTION"):
            errors.append("EXCEPTION terminal_reason must be 'EXCEPTION' or omitted")

    return errors


def validate_event(event: dict[str, Any]) -> None:
    errors = event_errors(event)
    if errors:
        raise TraceValidationError("; ".join(errors))


def terminal_reason_for(status: str) -> str:
    try:
        return TERMINAL_REASON_BY_STATUS[status]
    except KeyError as exc:  # pragma: no cover - guarded by callers
        raise TraceValidationError(f"no terminal_reason mapping for status {status!r}") from exc


__all__ = [
    "ALLOWED_STATUS_BY_EVENT",
    "COMMON_REQUIRED_FIELDS",
    "EVENT_TYPES",
    "SCHEMA_VERSION",
    "STATUSES",
    "TERMINAL_REASON_BY_STATUS",
    "TERMINAL_STATUSES",
    "TraceValidationError",
    "TraceWriteError",
    "event_errors",
    "terminal_reason_for",
    "validate_event",
]
