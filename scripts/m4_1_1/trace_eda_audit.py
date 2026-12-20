"""M4.1.1：Trace ↔ 真实 EDA 调用双向关联审计。

只读运行目录，不修改原始 Trace、日志或工程文件。

检查：
  1. M4.0-R3 协议完整性（复用 observability.audit_trace）；
  2. 每条 Trace 中的 EDA 调用证据都能落到真实 CLI 日志，且哈希/退出码一致；
  3. 每条真实 CLI 调用都能在 Trace 中找到对应事件（双向无遗漏）；
  4. 工程、器件、连线、网表、保存、重开、负向测试证据可逐项对应；
  5. 任何 simulated 证据、未闭合 span、stage/attempt 不一致都计入异常。

输出 ``trace_audit.json`` 与 ``protocol_audit.json``。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BACKEND = ROOT / "backend"
for _p in (str(BACKEND), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.observability import audit_trace  # noqa: E402

EXPECTED_STAGES = ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _read_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not path.exists():
        return events
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def _normalize_path(value: Any) -> str:
    text = str(value).replace("\\", "/")
    root = str(ROOT.resolve()).replace("\\", "/")
    if text.startswith(root + "/"):
        return text[len(root) + 1 :]
    return text


def _step(events: list[dict[str, Any]], stage: str, name: str) -> dict[str, Any] | None:
    for event in events:
        if (
            event.get("event_type") == "STEP"
            and event.get("stage") == stage
            and event.get("step") == name
            and event.get("status") != "RUNNING"
        ):
            return event
    return None


def _step_any(events: list[dict[str, Any]], stage: str, prefix: str) -> dict[str, Any] | None:
    for event in events:
        if (
            event.get("event_type") == "STEP"
            and event.get("stage") == stage
            and str(event.get("step") or "").startswith(prefix)
            and event.get("status") != "RUNNING"
        ):
            return event
    return None


def _check(checks: list[dict[str, Any]], check_id: str, ok: bool, detail: str,
           *, trace_ref: dict[str, Any] | None = None,
           eda_ref: dict[str, Any] | None = None) -> None:
    checks.append(
        {
            "id": check_id,
            "status": "PASS" if ok else "FAIL",
            "detail": detail,
            "trace_ref": trace_ref,
            "eda_ref": eda_ref,
        }
    )


def audit_run(run_dir: Path) -> dict[str, Any]:
    trace_path = run_dir / "execution_trace.jsonl"
    manifest = _load(run_dir / "run_manifest.json") or {}
    summary = _load(run_dir / "run_summary.json") or {}
    events = _read_events(trace_path)
    protocol = audit_trace(trace_path, run_id=(manifest.get("m4_1_1") or {}).get("run_id"))
    (run_dir / "protocol_audit.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    checks: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    def anomaly(code: str, detail: str, **extra: Any) -> None:
        entry = {"code": code, "detail": detail}
        entry.update(extra)
        anomalies.append(entry)

    # ------------------------------------------------------------ 1 协议
    _check(
        checks,
        "protocol_complete",
        protocol.get("final_status") == "COMPLETE" and not protocol.get("issues"),
        f"protocol final_status={protocol.get('final_status')}, issues={len(protocol.get('issues') or [])}",
        trace_ref={"file": "execution_trace.jsonl", "event_count": protocol.get("event_count")},
    )
    final_by_stage = protocol.get("final_by_stage") or {}
    missing_stages = [stage for stage in EXPECTED_STAGES if stage not in final_by_stage]
    _check(
        checks,
        "all_stages_present",
        not missing_stages,
        f"missing={missing_stages}",
        trace_ref={"final_by_stage": final_by_stage},
    )
    for stage in EXPECTED_STAGES:
        if stage in final_by_stage and final_by_stage[stage] in ("INTERRUPTED", "INVALID"):
            anomaly("STAGE_NOT_TERMINAL", f"{stage} final={final_by_stage[stage]}")
    for stage, status in final_by_stage.items():
        if status not in ("PASS", "UNKNOWN", "SKIPPED"):
            anomaly("STAGE_NOT_TERMINAL", f"{stage} final={status}")

    # ------------------------------------------------------ 2 Trace → EDA
    evidence: list[dict[str, Any]] = []
    for event in events:
        if event.get("event_type") != "STEP":
            continue
        data = event.get("data") or {}
        if isinstance(data, dict) and isinstance(data.get("eda_call"), dict):
            evidence.append(event)

    manifest_calls = ((manifest.get("cliLogs") or {}).get("calls")) or []
    log_dir = run_dir / "cli_logs"
    for position, event in enumerate(evidence):
        data = event.get("data") or {}
        call = data["eda_call"]
        log_name = call.get("cli_log_name")
        log_path = log_dir / f"{log_name}.json" if log_name else None
        ref = {"seq": event.get("seq"), "stage": event.get("stage"), "step": event.get("step")}
        if not log_path or not log_path.exists():
            anomaly("EVIDENCE_LOG_MISSING", f"log for {log_name!r} not found", trace_ref=ref)
            continue
        doc = _load(log_path) or {}
        file_sha = _sha_file(log_path)
        if data.get("log_file_sha256") and data["log_file_sha256"] != file_sha:
            anomaly(
                "EVIDENCE_LOG_HASH_MISMATCH",
                f"{log_name}: trace={data['log_file_sha256']} actual={file_sha}",
                trace_ref=ref,
            )
        stdout_sha = _sha_text(doc.get("stdout") or "")
        if data.get("log_stdout_sha256") and data["log_stdout_sha256"] != stdout_sha:
            anomaly("EVIDENCE_STDOUT_HASH_MISMATCH", f"{log_name}: stdout hash differs", trace_ref=ref)
        if doc.get("exitCode") != call.get("exit_code"):
            anomaly(
                "EVIDENCE_EXIT_MISMATCH",
                f"{log_name}: log exit={doc.get('exitCode')} trace exit={call.get('exit_code')}",
                trace_ref=ref,
            )
        if call.get("exit_code") != 0:
            anomaly("EDA_CALL_NONZERO_EXIT", f"{log_name} exit={call.get('exit_code')}", trace_ref=ref)
        if call.get("simulated") is not False or call.get("real_eda_api_called") is not True:
            anomaly(
                "SIMULATED_IN_REAL_RUN",
                f"{log_name}: simulated={call.get('simulated')} real={call.get('real_eda_api_called')}",
                trace_ref=ref,
            )
        if not call.get("response_sha256"):
            anomaly("EVIDENCE_RESPONSE_MISSING", f"{log_name}: response_sha256 is null", trace_ref=ref)
        expected_request = hashlib.sha256(
            json.dumps(data.get("cli_argv") or [], ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if call.get("request_sha256") != expected_request:
            anomaly("EVIDENCE_REQUEST_HASH_MISMATCH", f"{log_name}: request hash differs", trace_ref=ref)
        logged_argv = [_normalize_path(item) for item in (doc.get("argv") or [])]
        trace_argv = [_normalize_path(item) for item in (data.get("cli_argv") or [])]
        if logged_argv != trace_argv:
            anomaly(
                "EVIDENCE_ARGV_MISMATCH",
                f"{log_name}: logged argv differs from trace argv",
                trace_ref=ref,
                logged=logged_argv,
                trace=trace_argv,
            )
        index = call.get("evidence_ref", {}).get("record_index")
        if not isinstance(index, int) or index < 0 or index >= len(manifest_calls):
            anomaly("EVIDENCE_INDEX_OUT_OF_RANGE", f"{log_name}: record_index={index}", trace_ref=ref)
            continue
        manifest_call = manifest_calls[index]
        if manifest_call.get("logName") != log_name:
            anomaly(
                "EVIDENCE_INDEX_MISMATCH",
                f"index {index}: manifest={manifest_call.get('logName')} trace={log_name}",
                trace_ref=ref,
            )

    # ------------------------------------------------------ 3 EDA → Trace
    trace_by_index = {
        (event.get("data") or {})["eda_call"]["evidence_ref"]["record_index"]: event
        for event in evidence
        if isinstance((event.get("data") or {}).get("eda_call"), dict)
        and isinstance(((event.get("data") or {})["eda_call"].get("evidence_ref") or {}).get("record_index"), int)
    }
    trace_without_eda = [idx for idx in trace_by_index if idx >= len(manifest_calls)]
    eda_without_trace = [idx for idx in range(len(manifest_calls)) if idx not in trace_by_index]
    for idx in trace_without_eda:
        anomaly("TRACE_CALL_WITHOUT_EDA", f"record_index {idx} has no manifest CLI call")
    for idx in eda_without_trace:
        event = manifest_calls[idx]
        anomaly(
            "EDA_CALL_WITHOUT_TRACE",
            f"CLI call {event.get('logName')!r} (index {idx}) has no Trace event",
        )
    _check(
        checks,
        "bidirectional_call_mapping",
        not trace_without_eda and not eda_without_trace,
        f"trace_calls={len(trace_by_index)} manifest_calls={len(manifest_calls)} "
        f"trace_without_eda={trace_without_eda} eda_without_trace={eda_without_trace}",
        trace_ref={"evidence_events": len(evidence)},
        eda_ref={"manifest_calls": len(manifest_calls)},
    )

    # --------------------------------------------------- 4 业务证据映射
    artifacts = {
        "placement": _load(run_dir / "e2e_placement.json"),
        "wire_summary": _load(run_dir / "e2e_wire_creation_summary.json"),
        "actual_netlist": _load(run_dir / "e2e_actual_netlist.json"),
        "reopen": _load(run_dir / "e2e_l4_reopen.json"),
        "negative": _load(run_dir / "negative_cases.json"),
        "delivery": _load(run_dir / "delivery_check.json"),
    }

    # 4.1 工程创建 ↔ UUID / 文件
    create_step = _step(events, "S5", "create_project")
    project = manifest.get("project") or {}
    if create_step is None:
        anomaly("ARTIFACT_MISSING", "S5/create_project step missing")
    else:
        data = create_step.get("data") or {}
        project_path = Path(data.get("eprj3") or "")
        ok = (
            data.get("project_uuid") == project.get("project_id")
            and bool(data.get("session_id"))
            and project_path.exists()
        )
        _check(
            checks,
            "project_creation_linked",
            ok,
            f"uuid_match={data.get('project_uuid') == project.get('project_id')} exists={project_path.exists()}",
            trace_ref={"seq": create_step.get("seq"), "span_id": create_step.get("span_id")},
            eda_ref={"eprj3": data.get("eprj3"), "project_uuid": project.get("project_id")},
        )

    # 4.2 器件放置 ↔ UUID / 坐标
    place_step = _step(events, "S5", "place_all")
    placement = artifacts["placement"] or {}
    if place_step is None:
        anomaly("ARTIFACT_MISSING", "S5/place_all step missing")
    else:
        trace_components = {c["refdes"]: c for c in (place_step.get("data") or {}).get("components") or []}
        actual_components = {c["refdes"]: c for c in placement.get("components") or []}
        mismatches = []
        for refdes, comp in actual_components.items():
            trace_comp = trace_components.get(refdes)
            detail = comp.get("detail") or {}
            if trace_comp is None:
                mismatches.append(f"{refdes}:missing")
                continue
            if (
                trace_comp.get("primitiveId") != detail.get("primitiveId")
                or trace_comp.get("x") != detail.get("x")
                or trace_comp.get("y") != detail.get("y")
            ):
                mismatches.append(refdes)
        _check(
            checks,
            "placement_linked",
            not mismatches,
            f"components={len(actual_components)} mismatches={mismatches}",
            trace_ref={"seq": place_step.get("seq"), "span_id": place_step.get("span_id")},
            eda_ref={"file": "e2e_placement.json"},
        )

    # 4.3 连线 ↔ WIRE 组
    wire_step = _step(events, "S6", "create_wires")
    wire_summary = artifacts["wire_summary"] or {}
    if wire_step is None:
        anomaly("ARTIFACT_MISSING", "S6/create_wires step missing")
    else:
        data = wire_step.get("data") or {}
        ok = (
            data.get("actualWireGroups") == wire_summary.get("actualWireGroups")
            and data.get("plannedSegments") == wire_summary.get("plannedSegments")
            and len(data.get("nets") or []) == len(wire_summary.get("nets") or [])
        )
        _check(
            checks,
            "wires_linked",
            ok,
            f"wireGroups={data.get('actualWireGroups')} plannedSegments={data.get('plannedSegments')}",
            trace_ref={"seq": wire_step.get("seq"), "span_id": wire_step.get("span_id")},
            eda_ref={"file": "e2e_wire_creation_summary.json"},
        )

    # 4.4 网表验证 ↔ 实际网表
    netlist_step = _step(events, "S7", "validate_netlist")
    actual = artifacts["actual_netlist"] or {}
    if netlist_step is None:
        anomaly("ARTIFACT_MISSING", "S7/validate_netlist step missing")
    else:
        data = netlist_step.get("data") or {}
        ok = (
            data.get("netCount") == len(actual.get("nets") or {})
            and data.get("pinCount") == len(actual.get("pinToNet") or {})
            and data.get("readMethod") == actual.get("readMethod")
            and (data.get("crossCheck") or {}).get("jlc_vs_protel_identical")
            == (actual.get("crossCheck") or {}).get("jlc_vs_protel_identical")
        )
        _check(
            checks,
            "netlist_linked",
            ok,
            f"nets={data.get('netCount')} pins={data.get('pinCount')} readMethod={data.get('readMethod')}",
            trace_ref={"seq": netlist_step.get("seq"), "span_id": netlist_step.get("span_id")},
            eda_ref={"file": "e2e_actual_netlist.json"},
        )

    # 4.5 保存 ↔ 保存前后哈希
    save_step = _step(events, "S6", "save")
    reopen = artifacts["reopen"] or {}
    if save_step is None:
        anomaly("ARTIFACT_MISSING", "S6/save step missing")
    else:
        data = save_step.get("data") or {}
        after = data.get("after") or {}
        before_hashes = reopen.get("hashesBefore") or {}
        ok = bool(after.get("eprj3")) and all(
            after.get(name) == before_hashes.get(name) for name in before_hashes
        )
        _check(
            checks,
            "save_hashes_linked",
            ok,
            f"save_after={after} l4_hashesBefore={before_hashes}",
            trace_ref={"seq": save_step.get("seq"), "span_id": save_step.get("span_id")},
            eda_ref={"file": "e2e_l4_reopen.json#hashesBefore"},
        )

    # 4.6 重开 ↔ 重开后快照/哈希
    persist_step = _step(events, "S9", "validate_persistence")
    reopen_compare = _step(events, "S9", "netlist_before_after_compare")
    if persist_step is None or reopen_compare is None:
        anomaly("ARTIFACT_MISSING", "S9 persistence steps missing")
    else:
        data = persist_step.get("data") or {}
        ok = (
            data.get("hashesAfter") == reopen.get("hashesAfter")
            and data.get("identical") == (reopen.get("diff") or {}).get("identical")
            and (reopen_compare.get("data") or {}).get("identical") == reopen.get("netlistIdentical")
            and reopen.get("netlistIdentical") is True
        )
        _check(
            checks,
            "reopen_linked",
            ok,
            f"identical={data.get('identical')} netlistIdentical={reopen.get('netlistIdentical')}",
            trace_ref={"seq": persist_step.get("seq"), "span_id": persist_step.get("span_id")},
            eda_ref={"file": "e2e_l4_reopen.json#hashesAfter"},
        )

    # 4.7 负向测试 ↔ 独立测试工程结果
    negative_step = _step(events, "S8", "negative_tests")
    negative = artifacts["negative"] or {}
    if negative_step is None:
        anomaly("ARTIFACT_MISSING", "S8/negative_tests step missing")
    else:
        data = negative_step.get("data") or {}
        actual_cases = {case.get("id"): case for case in negative.get("cases") or []}
        trace_cases = {case.get("id"): case for case in data.get("cases") or []}
        mismatches = [
            case_id
            for case_id, case in actual_cases.items()
            if (trace_cases.get(case_id) or {}).get("detectedCodes") != case.get("detectedCodes")
            or (trace_cases.get(case_id) or {}).get("pass") != case.get("pass")
        ]
        ok = (
            not mismatches
            and data.get("summary") == negative.get("summary")
            and (negative.get("summary") or {}).get("pass") is True
        )
        _check(
            checks,
            "negative_linked",
            ok,
            f"cases={len(actual_cases)} mismatches={mismatches} summary={negative.get('summary')}",
            trace_ref={"seq": negative_step.get("seq"), "span_id": negative_step.get("span_id")},
            eda_ref={"file": "negative_cases.json"},
        )

    # 4.8 冻结完整性
    frozen = manifest.get("frozenIntegrity") or {}
    _check(
        checks,
        "frozen_artifacts_unchanged",
        frozen.get("unchanged") is True,
        f"unchanged={frozen.get('unchanged')}",
        eda_ref={"before": (frozen.get("before") or {}).get("file_counts"),
                 "after": (frozen.get("after") or {}).get("file_counts")},
    )
    if frozen.get("unchanged") is not True:
        anomaly("FROZEN_CHANGED", "M3.0–M3.4 frozen hashes changed during the run")

    # 4.9 交付与终态一致性
    delivery = artifacts["delivery"] or {}
    _check(
        checks,
        "delivery_reopen_verified",
        delivery.get("reopenVerified") is True,
        f"reopenVerified={delivery.get('reopenVerified')}",
        eda_ref={"file": "delivery_check.json"},
    )
    if delivery.get("reopenVerified") is not True:
        anomaly("DELIVERY_NOT_VERIFIED", "delivery_check.reopenVerified is not true")

    if any(item["status"] == "FAIL" for item in checks):
        for item in checks:
            if item["status"] == "FAIL":
                anomaly("CHECK_FAILED", f"{item['id']}: {item['detail']}")

    passed = sum(1 for item in checks if item["status"] == "PASS")
    result = {
        "schema": "M4.1.1.TraceEdaAudit.v1",
        "generated_at": _utc_now(),
        "run_id": (manifest.get("m4_1_1") or {}).get("run_id"),
        "project_name": (manifest.get("m4_1_1") or {}).get("project_name"),
        "trace_file": "execution_trace.jsonl",
        "protocol": {
            "final_status": protocol.get("final_status"),
            "final_by_stage": final_by_stage,
            "event_count": protocol.get("event_count"),
            "issue_count": len(protocol.get("issues") or []),
            "issues": protocol.get("issues") or [],
        },
        "bidirectional": {
            "trace_calls": len(trace_by_index),
            "eda_calls": len(manifest_calls),
            "matched": len(set(trace_by_index) & set(range(len(manifest_calls)))),
            "trace_without_eda": trace_without_eda,
            "eda_without_trace": eda_without_trace,
        },
        "checks": checks,
        "anomalies": anomalies,
        "summary": {
            "checks": len(checks),
            "passed": passed,
            "failed": len(checks) - passed,
            "anomalies": len(anomalies),
            "verdict": "PASS" if passed == len(checks) and not anomalies else "FAIL",
        },
        "terminal": {
            "run_status": (manifest.get("terminal") or {}).get("status"),
            "electricalConnectivity": (manifest.get("terminal") or {}).get("electricalConnectivity"),
            "parameterValidation": (manifest.get("terminal") or {}).get("parameterValidation"),
        },
        "run_summary": summary,
    }
    (run_dir / "trace_audit.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="M4.1.1 Trace ↔ EDA audit")
    parser.add_argument("--run-dir", required=True)
    args = parser.parse_args(argv)
    result = audit_run(Path(args.run_dir))
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0 if result["summary"]["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
