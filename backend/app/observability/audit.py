"""M4.0 Trace 审计器。

只读原始 ``execution_trace.jsonl``，计算但不篡改：

- 未闭合 ``STAGE_START`` → ``INTERRUPTED``；
- 单独 ``STAGE_END(SKIPPED)`` → ``SKIPPED_WITHOUT_START``，不判 ORPHAN；
- 重试历史保留，旧尝试只在审计结果中标记 ``SUPERSEDED``；
- 阶段最终状态取最高 ``attempt`` 的有效终态；
- span 闭合、重复、可追溯性检查。

审计结果写入独立 ``trace_audit.json``。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .events import TERMINAL_STATUSES, event_errors

AUDIT_SCHEMA = "TraceAudit.v1"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_trace(trace_path: Path | str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """读取 JSONL，保留原始顺序；格式错误只记录 issue，不抛出。"""
    events: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    path = Path(trace_path)
    if not path.exists():
        return events, [{"code": "TRACE_MISSING", "detail": path.name}]
    with path.open("r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                issues.append(
                    {"code": "MALFORMED_JSON", "line": lineno, "detail": str(exc)}
                )
                continue
            if not isinstance(event, dict):
                issues.append({"code": "MALFORMED_JSON", "line": lineno, "detail": "not an object"})
                continue
            events.append(event)
    last_seq = 0
    for event in events:
        seq = event.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool):
            continue
        if seq <= last_seq:
            issues.append(
                {
                    "code": "SEQ_NOT_MONOTONIC",
                    "seq": seq,
                    "detail": f"seq {seq} is not greater than previous seq {last_seq}",
                }
            )
        last_seq = max(last_seq, seq)
    return events, issues


def _instance(
    stage: str,
    stage_instance_id: str,
    attempt: int,
    root_span_id: str,
    *,
    started_at: str | None = None,
) -> dict[str, Any]:
    return {
        "stage": stage,
        "stage_instance_id": stage_instance_id,
        "attempt": attempt,
        "root_span_id": root_span_id,
        "raw_status": "RUNNING",
        "audit_status": "RUNNING",
        "started_at": started_at,
        "ended_at": None,
        "last_seq": 0,
        "has_end": False,
        "superseded": False,
        "superseded_by_attempt": None,
        "reason": None,
        "flags": [],
        "valid": True,
        "issues": [],
        "steps": [],
        "exceptions": [],
        "_spans": {root_span_id},
        "_parents": {root_span_id: None},
        "_step_by_span": {},
    }


def _add_issue(result: dict[str, Any], instance: dict[str, Any] | None, code: str, detail: str,
               *, seq: int | None = None, invalidates: bool = True) -> None:
    issue = {"code": code, "detail": detail}
    if seq is not None:
        issue["seq"] = seq
    if instance is None:
        result["issues"].append(issue)
        return
    issue["stage_instance_id"] = instance["stage_instance_id"]
    instance["issues"].append(issue)
    result["issues"].append(dict(issue))
    if invalidates:
        instance["valid"] = False


def _traceable(span_id: str, parents: dict[str, str | None], root: str) -> bool:
    seen: set[str] = set()
    current: str | None = span_id
    while current is not None:
        if current in seen:
            return False
        seen.add(current)
        if current == root:
            return True
        current = parents.get(current)
    return False


def audit_events(
    events: list[dict[str, Any]],
    initial_issues: list[dict[str, Any]] | None = None,
    *,
    run_id: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema": AUDIT_SCHEMA,
        "run_id": run_id,
        "generated_at": _utc_now(),
        "event_count": len(events),
        "issues": list(initial_issues or []),
        "stages": [],
        "final_by_stage": {},
        "final_status": "INCOMPLETE",
    }
    instances: dict[str, dict[str, Any]] = {}

    for event in events:
        errors = event_errors(event)
        if errors:
            result["issues"].append(
                {
                    "code": "INVALID_EVENT",
                    "seq": event.get("seq"),
                    "detail": "; ".join(errors),
                }
            )
        event_type = event.get("event_type")
        instance_id = event.get("stage_instance_id")
        seq = event.get("seq") if isinstance(event.get("seq"), int) else None
        stage = event.get("stage")
        attempt = event.get("attempt")
        span_id = event.get("span_id")

        if event_type in ("STEP", "STAGE_END", "EXCEPTION") and not instance_id:
            result["issues"].append(
                {
                    "code": "ORPHAN_EVENT",
                    "seq": seq,
                    "event_type": event_type,
                    "detail": "STEP/STAGE_END/EXCEPTION without stage_instance_id",
                }
            )
            continue

        if event_type == "STAGE_START":
            if instance_id in instances:
                _add_issue(
                    result,
                    instances[instance_id],
                    "DUPLICATE_STAGE_START",
                    "second STAGE_START for the same stage_instance_id",
                    seq=seq,
                )
                continue
            instances[instance_id] = _instance(
                str(stage),
                str(instance_id),
                int(attempt) if isinstance(attempt, int) else 0,
                str(span_id),
                started_at=event.get("started_at"),
            )
            instances[instance_id]["last_seq"] = seq or 0
            continue

        instance = instances.get(instance_id) if instance_id else None
        if event_type == "STAGE_END" and instance is None:
            if event.get("status") == "SKIPPED":
                skipped = _instance(
                    str(stage),
                    str(instance_id),
                    int(attempt) if isinstance(attempt, int) else 0,
                    str(span_id),
                )
                skipped["raw_status"] = "SKIPPED"
                skipped["audit_status"] = "SKIPPED"
                skipped["ended_at"] = event.get("ended_at")
                skipped["has_end"] = True
                skipped["last_seq"] = seq or 0
                skipped["flags"].append("SKIPPED_WITHOUT_START")
                skipped["reason"] = "STAGE_END(SKIPPED) without STAGE_START"
                instances[instance_id] = skipped
            else:
                result["issues"].append(
                    {
                        "code": "ORPHAN_EVENT",
                        "seq": seq,
                        "event_type": "STAGE_END",
                        "detail": "STAGE_END without matching STAGE_START",
                    }
                )
            continue

        if instance is None:
            result["issues"].append(
                {
                    "code": "ORPHAN_EVENT",
                    "seq": seq,
                    "event_type": event_type,
                    "detail": f"{event_type} references unknown stage_instance_id",
                }
            )
            continue

        instance["last_seq"] = max(instance["last_seq"], seq or 0)

        if stage is not None and stage != instance["stage"]:
            _add_issue(
                result,
                instance,
                "STAGE_MISMATCH",
                f"event stage {stage!r} != instance stage {instance['stage']!r}",
                seq=seq,
            )
        if attempt is not None and attempt != instance["attempt"]:
            _add_issue(
                result,
                instance,
                "ATTEMPT_MISMATCH",
                f"event attempt {attempt!r} != instance attempt {instance['attempt']!r}",
                seq=seq,
            )

        if event_type == "STEP":
            existing_step = instance["_step_by_span"].get(span_id)
            if existing_step is not None:
                # 同一个 STEP 的 RUNNING → 终态是合法配对，不是重复 span。
                if existing_step["status"] == "RUNNING" and event.get("step") == existing_step["step"]:
                    existing_step["status"] = event.get("status")
                    existing_step["ended_at"] = event.get("ended_at")
                else:
                    _add_issue(
                        result,
                        instance,
                        "DUPLICATE_SPAN",
                        f"span_id {span_id} already used in this stage instance",
                        seq=seq,
                    )
            elif span_id == instance["root_span_id"]:
                _add_issue(
                    result,
                    instance,
                    "DUPLICATE_SPAN",
                    f"STEP must not reuse the stage root span {span_id}",
                    seq=seq,
                )
            else:
                instance["_spans"].add(span_id)
                instance["_parents"][span_id] = event.get("parent_span_id") or instance["root_span_id"]
                record = {
                    "seq": seq,
                    "step": event.get("step"),
                    "status": event.get("status"),
                    "span_id": span_id,
                    "parent_span_id": event.get("parent_span_id"),
                    "started_at": event.get("started_at"),
                    "ended_at": event.get("ended_at"),
                }
                instance["steps"].append(record)
                instance["_step_by_span"][span_id] = record
        elif event_type == "EXCEPTION":
            if span_id in instance["_spans"]:
                _add_issue(
                    result,
                    instance,
                    "DUPLICATE_SPAN",
                    f"span_id {span_id} already used in this stage instance",
                    seq=seq,
                )
            else:
                instance["_spans"].add(span_id)
            instance["_parents"][span_id] = event.get("parent_span_id") or instance["root_span_id"]
            instance["exceptions"].append(
                {
                    "seq": seq,
                    "exception_type": event.get("exception_type"),
                    "error": event.get("error"),
                    "span_id": span_id,
                    "parent_span_id": event.get("parent_span_id"),
                    "ended_at": event.get("ended_at"),
                }
            )
        elif event_type == "STAGE_END":
            if instance["has_end"]:
                _add_issue(
                    result,
                    instance,
                    "DUPLICATE_STAGE_END",
                    "second STAGE_END for the same stage instance",
                    seq=seq,
                )
                continue
            instance["has_end"] = True
            instance["raw_status"] = str(event.get("status"))
            instance["ended_at"] = event.get("ended_at")
            if span_id != instance["root_span_id"]:
                _add_issue(
                    result,
                    instance,
                    "STAGE_END_SPAN_MISMATCH",
                    "STAGE_END.span_id must equal STAGE_START.span_id",
                    seq=seq,
                )

    for instance in instances.values():
        if instance["has_end"]:
            instance["raw_status"] = instance["raw_status"]
            instance["audit_status"] = instance["raw_status"] if instance["valid"] else "INVALID"
            instance["reason"] = f"STAGE_END({instance['raw_status']})"
        else:
            instance["raw_status"] = "INTERRUPTED"
            instance["audit_status"] = "INVALID" if not instance["valid"] else "INTERRUPTED"
            instance["reason"] = "STAGE_START without STAGE_END"
            instance["flags"].append("UNCLOSED_STAGE_START")
            result["issues"].append(
                {
                    "code": "UNCLOSED_STAGE",
                    "stage_instance_id": instance["stage_instance_id"],
                    "detail": "STAGE_START without STAGE_END (INTERRUPTED)",
                }
            )
        for step in instance["steps"]:
            if not _traceable(step["span_id"], instance["_parents"], instance["root_span_id"]):
                _add_issue(
                    result,
                    instance,
                    "UNTRACEABLE_SPAN",
                    f"STEP span {step['span_id']} cannot be traced to stage root",
                    seq=step["seq"],
                )
        for exc in instance["exceptions"]:
            if not _traceable(exc["span_id"], instance["_parents"], instance["root_span_id"]):
                _add_issue(
                    result,
                    instance,
                    "UNTRACEABLE_SPAN",
                    f"EXCEPTION span {exc['span_id']} cannot be traced to stage root",
                    seq=exc["seq"],
                )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for instance in instances.values():
        grouped.setdefault(instance["stage"], []).append(instance)

    stages_out: list[dict[str, Any]] = []
    final_by_stage: dict[str, str] = {}
    for stage, group in sorted(grouped.items()):
        ordered = sorted(group, key=lambda item: item["attempt"])
        seen_attempts: set[int] = set()
        for item in ordered:
            if item["attempt"] in seen_attempts:
                _add_issue(
                    result,
                    item,
                    "DUPLICATE_ATTEMPT",
                    f"attempt {item['attempt']} appears more than once for stage {stage}",
                )
            seen_attempts.add(item["attempt"])
        finalized = ordered[-1]
        for item in ordered[:-1]:
            item["superseded"] = True
            item["superseded_by_attempt"] = finalized["attempt"]
        if finalized["has_end"] and finalized["valid"] and finalized["raw_status"] in TERMINAL_STATUSES:
            final_by_stage[stage] = finalized["raw_status"]
        elif finalized["has_end"] and not finalized["valid"]:
            final_by_stage[stage] = "INVALID"
        else:
            final_by_stage[stage] = "INTERRUPTED"
        for item in ordered:
            item["spans"] = sorted(item.pop("_spans"))
            item["span_parents"] = dict(item.pop("_parents"))
            item.pop("_step_by_span", None)
            stages_out.append(item)

    trace_complete = (
        bool(events)
        and not result["issues"]
        and all(instance["has_end"] and instance["valid"] for instance in instances.values())
        and all(status not in ("INTERRUPTED", "INVALID") for status in final_by_stage.values())
    )
    result["stages"] = stages_out
    result["final_by_stage"] = final_by_stage
    result["final_status"] = "COMPLETE" if trace_complete else "INCOMPLETE"
    if not events:
        result["issues"].append({"code": "EMPTY_TRACE", "detail": "no events recorded"})
    return result


def audit_trace(
    trace_path: Path | str,
    *,
    audit_path: Path | str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    events, initial_issues = read_trace(trace_path)
    result = audit_events(events, initial_issues, run_id=run_id)
    result["trace_file"] = Path(trace_path).name
    if audit_path is not None:
        target = Path(audit_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


__all__ = ["AUDIT_SCHEMA", "audit_events", "audit_trace", "read_trace"]
