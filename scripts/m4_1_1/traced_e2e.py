"""M4.1.1：把 M4.0 TraceRecorder 非侵入式接入 M3.4 真实 E2E 执行。

设计约束（任务书 Task B1）：
  - 不修改 ``scripts/m3_4/*`` 任何源文件或冻结产物；
  - 不复制 M3.4 业务逻辑，只在运行时包装 ``run_e2e.run`` 使用的函数对象；
  - 默认行为不变：只有本入口显式安装包装器时才会产生 Trace；
  - Trace 事件在真实调用前后即时写入，不从事后结果补造；
  - 真实 EDA 调用与模拟证据严格区分（simulated=false, real_eda_api_called=true）。

运行：
  python scripts/m4_1_1/traced_e2e.py
  python scripts/m4_1_1/traced_e2e.py --run-dir scripts/m4_1_1/out/<dir> --fsync
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BACKEND = ROOT / "backend"
M3_4 = ROOT / "scripts" / "m3_4"
for _p in (str(BACKEND), str(M3_4), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.execution import EdaCli, sha256_file  # noqa: E402
from app.observability import TraceRecorder, make_eda_call, new_call_id  # noqa: E402
from app.observability.paths import sha256_bytes  # noqa: E402

import negative_reg  # noqa: E402
import run_e2e  # noqa: E402

PIPELINE_STAGES = ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9")
EDA_INVOKE_TIMEOUT_MS = 300000


# --------------------------------------------------------------------- 工具
def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def _sha_json(value: Any) -> str:
    return sha256_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def _relative(path: Path | str) -> str:
    target = Path(path)
    try:
        return target.resolve().relative_to(ROOT.resolve()).as_posix()
    except (ValueError, OSError):
        return str(target).replace("\\", "/")


def _sanitize_arg(value: Any) -> str:
    text = str(value)
    try:
        path = Path(text)
        if path.is_absolute():
            resolved = path.resolve()
            if resolved.is_relative_to(ROOT.resolve()):
                return resolved.relative_to(ROOT.resolve()).as_posix()
    except (OSError, ValueError):
        pass
    return text.replace("\\", "/")


def _lceda_args(argv: list[str]) -> list[str]:
    rest = list(argv[2:]) if len(argv) >= 2 else list(argv)
    while len(rest) >= 2 and rest[0] == "--log":
        rest = rest[2:]
    return rest


def _hash_tree(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        result[str(path.relative_to(root))] = sha256_file(path)
    return result


def _environment() -> dict[str, Any]:
    return run_e2e._environment()


def _git() -> dict[str, Any]:
    return run_e2e._git()


def frozen_snapshot() -> dict[str, Any]:
    """M3.0–M3.4 冻结范围 + M3 文档的只读哈希快照。"""
    history = run_e2e.history_hashes()
    docs = {
        path.name: sha256_file(path)
        for path in sorted((ROOT / "docs").glob("eda_m3_*.md"))
        if path.is_file()
    }
    m3_4_out = _hash_tree(ROOT / "scripts" / "m3_4" / "out")
    m3_4_logs = _hash_tree(ROOT / "scripts" / "m3_4" / "logs")
    return {
        "captured_at": _utc_now(),
        "history": history,
        "m3_4_out": m3_4_out,
        "m3_4_logs": m3_4_logs,
        "m3_docs": docs,
        "git_head": (_git() or {}).get("head"),
        "file_counts": {
            "m3_4_out": len(m3_4_out),
            "m3_4_logs": len(m3_4_logs),
            "m3_docs": len(docs),
        },
    }


def frozen_fingerprint(snapshot: dict[str, Any]) -> dict[str, Any]:
    """用于前后相等的冻结指纹；排除采集时间与运行时 git 状态。"""
    return {
        "history": snapshot.get("history"),
        "m3_4_out": snapshot.get("m3_4_out"),
        "m3_4_logs": snapshot.get("m3_4_logs"),
        "m3_docs": snapshot.get("m3_docs"),
    }


def build_manifest(
    state: dict[str, Any],
    namespace: argparse.Namespace,
    cli: Any,
    started: datetime,
    ended: datetime,
    pre_snapshot: dict[str, Any],
    post_snapshot: dict[str, Any],
    environment: dict[str, Any],
    git: dict[str, Any],
) -> dict[str, Any]:
    """组装 M3.4 manifest；historyHashes 只比较裸哈希，不比较 captured_at。"""
    return run_e2e._manifest(
        state,
        namespace,
        cli,
        started,
        ended,
        pre_snapshot.get("history") or {},
        post_snapshot.get("history") or {},
        environment,
        git,
    )


# --------------------------------------------------------------- EDA 证据
def _derive_operation(log_name: str | None, args: list[str]) -> str:
    name = (log_name or "").lower()
    if "create_project" in name:
        return "DMT_Project.createProject"
    if "create_schematic" in name:
        return "dmt_Schematic.createSchematic"
    if "place_components" in name:
        return "sch_SourcePrimitiveComponent.add(place)"
    if "create_wires" in name:
        return "sch_PrimitiveWire.create"
    if name.endswith("_save") or name == "save":
        return "DMT_Project.save"
    if "read_netlist" in name:
        return "sch_Netlist.getNetlist"
    if "snapshot" in name:
        return "sch_SourcePrimitiveComponent.get(snapshot)"
    if "resolve" in name:
        return "dmt_Schematic.getAllSchematicsInfo"
    if "read_device" in name:
        return "lib_Device.get"
    if name.endswith("_close") or "close" in name:
        return "session.close"
    if name.endswith("_open") or "open" in name:
        return "open(--path)" if "--path" in args else "open(bare)"
    if name.startswith("080_") or "_neg_" in name:
        return "sch_PrimitiveWire.create(negative)"
    return "cli:" + " ".join(args[:3])


def _session_from_args(args: list[str]) -> str | None:
    if not args:
        return None
    if args[0] == "invoke" and "--session" in args:
        try:
            return args[args.index("--session") + 1]
        except IndexError:
            return None
    if args[0] == "session" and len(args) >= 3 and args[1] == "close":
        return args[2]
    return None


@dataclass
class TracingEdaCli(EdaCli):
    """在真实 EdaCli 之上记录每一次 CLI 调用证据。"""

    tracer: "TraceHooks" = None  # type: ignore[assignment]
    invoke_timeout_ms: int = EDA_INVOKE_TIMEOUT_MS

    def run(self, args, log_name=None, timeout=None):  # type: ignore[override]
        record = super().run(args, log_name=log_name, timeout=timeout)
        self.tracer.on_cli_call(record)
        return record

    def invoke(self, session_id, code_file, log_name=None, timeout=None):  # type: ignore[override]
        """真实 invoke；显式给出更大的 EDA 侧预算（默认 60s 在慢渲染时会过早超时）。

        该参数只影响 CLI 等待预算，不改变代码内容、会话、工程或电路参数；
        实际 argv 会完整记录在 Trace/CLI 日志中。
        """
        args = [
            "invoke",
            "--session",
            session_id,
            "--code-file",
            str(code_file).replace("\\", "/"),
            "--timeout",
            str(int(self.invoke_timeout_ms)),
        ]
        return self.call(args, log_name=log_name, timeout=timeout)


# ---------------------------------------------------------------- 阶段包装
class TraceHooks:
    def __init__(
        self,
        recorder: TraceRecorder,
        *,
        project_name: str,
        run_dir: Path,
        log_dir: Path,
        work_dir: Path,
        plan_dir: Path,
    ):
        self.recorder = recorder
        self.project_name = project_name
        self.run_dir = run_dir
        self.log_dir = log_dir
        self.work_dir = work_dir
        self.plan_dir = plan_dir
        self._attempts: dict[str, int] = {}
        self._open: dict[str, Any] = {}
        self._stack: list[str] = []
        self._installed: list[tuple[str, Any]] = []
        self._const_originals: dict[str, Any] = {}
        self.stage_order: list[str] = []
        self.cli_calls: list[dict[str, Any]] = []
        self.specs: list[Any] | None = None
        self.placement: dict[str, Any] | None = None
        self.wire_plan: dict[str, Any] | None = None
        self.wire_record: dict[str, Any] | None = None
        self.save_info: dict[str, Any] | None = None
        self.net_actual: dict[str, Any] | None = None
        self.comparison: dict[str, Any] | None = None
        self.geometry: dict[str, Any] | None = None
        self.crossings: dict[str, Any] | None = None
        self.wire_stats: dict[str, Any] | None = None
        self.wire_stats_after: dict[str, Any] | None = None
        self.persistence: dict[str, Any] | None = None
        self.net_after: dict[str, Any] | None = None
        self.netlist_calls = 0
        self.negative: dict[str, Any] | None = None
        self._wire_summary_calls = 0

    # ------------------------------------------------------------ 阶段基础
    def _begin(self, stage: str, data: dict[str, Any] | None = None):
        attempt = self._attempts.get(stage, 0) + 1
        self._attempts[stage] = attempt
        scope = self.recorder.start_stage(stage, attempt, data=data)
        self._open[stage] = scope
        self._stack.append(stage)
        self.stage_order.append(stage)
        return scope

    def _ensure(self, stage: str, data: dict[str, Any] | None = None):
        return self._open.get(stage) or self._begin(stage, data)

    def _end(self, stage: str, status: str, data: dict[str, Any] | None = None) -> None:
        scope = self._open.pop(stage, None)
        if scope is not None:
            if stage in self._stack:
                self._stack.remove(stage)
            if not scope.ended:
                scope.end(status, data=data)

    def _fail(self, stage: str, exc: BaseException) -> None:
        scope = self._open.get(stage)
        if scope is not None and not scope.ended:
            scope.exception(type(exc).__name__, str(exc))
        self._end(stage, "FAIL")

    def _step(self, stage: str, name: str, status: str = "PASS", data: dict[str, Any] | None = None) -> None:
        scope = self._open.get(stage)
        if scope is None:
            raise RuntimeError(f"cannot record step {name!r}: stage {stage} is not open")
        step = scope.step(name, data=data)
        step.mark_terminal(status)

    def current_stage(self) -> str | None:
        return self._stack[-1] if self._stack else None

    def finalize_open(self, *, status: str = "UNKNOWN", reason: str = "run ended before stage completed") -> None:
        for stage in list(reversed(self._stack)):
            self._end(stage, status, {"finalized_by": "trace_adapter", "reason": reason})

    def fail_open(self, exc: BaseException) -> None:
        for stage in list(reversed(self._stack)):
            self._fail(stage, exc)

    def mark_missing_skipped(self, state: dict[str, Any]) -> None:
        seen = {stage for stage in PIPELINE_STAGES if self._attempts.get(stage)}
        for stage in PIPELINE_STAGES:
            if stage in seen:
                continue
            self.recorder.standalone_skipped(
                stage,
                1,
                reason=f"not reached; terminal={state.get('finalStatus')}",
                data={"terminal": state.get("finalStatus")},
            )

    # ------------------------------------------------------------ CLI 证据
    def on_cli_call(self, record) -> None:
        stage = self.current_stage()
        if stage is None:
            raise RuntimeError(
                f"EDA CLI call {record.log_name!r} happened outside any traced stage; "
                "the adapter must not produce unattributed real-call evidence"
            )
        args = _lceda_args(list(record.argv))
        sanitized = [_sanitize_arg(arg) for arg in args]
        index = len(self.cli_calls)
        log_path = self.log_dir / f"{record.log_name}.json" if record.log_name else None
        log_doc: dict[str, Any] | None = None
        if log_path is not None and log_path.exists():
            try:
                log_doc = json.loads(log_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                log_doc = None
        parsed = record.parsed
        if isinstance(parsed, dict) and parsed.get("ok") is True:
            status = "SUCCESS"
        elif record.exit_code != 0:
            status = "FAILED"
        else:
            status = "NOT_PARSED"
        call = make_eda_call(
            operation=_derive_operation(record.log_name, args),
            request=sanitized,
            response=record.stdout,
            cli_log_name=str(record.log_name),
            record_index=index,
            session_id=_session_from_args(args),
            exit_code=record.exit_code,
            result_status=status,
            argv_hash=_sha_json(sanitized),
        )
        data = {
            "eda_call": call.to_dict(),
            "cli_argv": sanitized,
            "sanitized_paths": True,
            "log_file": _relative(log_path) if log_path else None,
            "log_file_sha256": sha256_file(log_path) if log_path and log_path.exists() else None,
            "log_stdout_sha256": _sha_text(log_doc.get("stdout") or "") if log_doc else None,
            "log_exit_code": log_doc.get("exitCode") if log_doc else None,
        }
        self._step(stage, f"eda_call:{record.log_name}", "PASS" if record.exit_code == 0 else "FAIL", data)
        self.cli_calls.append(
            {
                "call_id": data["eda_call"]["call_id"],
                "log_name": record.log_name,
                "record_index": index,
                "operation": data["eda_call"]["operation"],
                "stage": stage,
                "log_file": data["log_file"],
            }
        )

    def latest_call(self, *, log_contains: str) -> dict[str, Any] | None:
        for entry in reversed(self.cli_calls):
            if log_contains in str(entry.get("log_name") or ""):
                return entry
        return None

    # ------------------------------------------------------------ 安装/卸载
    def install(self) -> None:
        originals = {
            "generate_plan": run_e2e.generate_plan,
            "write_artifacts": run_e2e.write_artifacts,
            "_build_specs": run_e2e._build_specs,
            "create_project": run_e2e.create_project,
            "ensure_schematic_page": run_e2e.ensure_schematic_page,
            "place_all": run_e2e.place_all,
            "plan_wires": run_e2e.plan_wires,
            "create_wires": run_e2e.create_wires,
            "save": run_e2e.save,
            "validate_netlist": run_e2e.validate_netlist,
            "wire_summary": run_e2e.wire_summary,
            "verify_geometry": run_e2e.verify_geometry,
            "enumerate_crossings": run_e2e.enumerate_crossings,
            "validate_persistence": run_e2e.validate_persistence,
            "close": run_e2e.close,
            "OUT": run_e2e.OUT,
            "WORK": run_e2e.WORK,
            "PLAN_DIR": run_e2e.PLAN_DIR,
            "LOG_DIR": run_e2e.LOG_DIR,
        }
        self._const_originals = {
            "OUT": run_e2e.OUT,
            "WORK": run_e2e.WORK,
            "PLAN_DIR": run_e2e.PLAN_DIR,
            "LOG_DIR": run_e2e.LOG_DIR,
        }
        run_e2e.OUT = self.run_dir
        run_e2e.WORK = self.work_dir
        run_e2e.PLAN_DIR = self.plan_dir
        run_e2e.LOG_DIR = self.log_dir
        run_e2e.generate_plan = self._wrap_generate_plan(originals["generate_plan"])
        run_e2e.write_artifacts = self._wrap_write_artifacts(originals["write_artifacts"])
        run_e2e._build_specs = self._wrap_build_specs(originals["_build_specs"])
        run_e2e.create_project = self._wrap_create_project(originals["create_project"])
        run_e2e.ensure_schematic_page = self._wrap_schematic(originals["ensure_schematic_page"])
        run_e2e.place_all = self._wrap_place_all(originals["place_all"])
        run_e2e.plan_wires = self._wrap_plan_wires(originals["plan_wires"])
        run_e2e.create_wires = self._wrap_create_wires(originals["create_wires"])
        run_e2e.save = self._wrap_save(originals["save"])
        run_e2e.validate_netlist = self._wrap_validate_netlist(originals["validate_netlist"])
        run_e2e.wire_summary = self._wrap_wire_summary(originals["wire_summary"])
        run_e2e.verify_geometry = self._wrap_geometry(originals["verify_geometry"])
        run_e2e.enumerate_crossings = self._wrap_crossings(originals["enumerate_crossings"])
        run_e2e.validate_persistence = self._wrap_persistence(originals["validate_persistence"])
        run_e2e.close = self._wrap_close(originals["close"])

        self._installed.append(("run_e2e.generate_plan", originals["generate_plan"]))
        self._installed.append(("run_e2e.write_artifacts", originals["write_artifacts"]))
        self._installed.append(("run_e2e._build_specs", originals["_build_specs"]))
        self._installed.append(("run_e2e.create_project", originals["create_project"]))
        self._installed.append(("run_e2e.ensure_schematic_page", originals["ensure_schematic_page"]))
        self._installed.append(("run_e2e.place_all", originals["place_all"]))
        self._installed.append(("run_e2e.plan_wires", originals["plan_wires"]))
        self._installed.append(("run_e2e.create_wires", originals["create_wires"]))
        self._installed.append(("run_e2e.save", originals["save"]))
        self._installed.append(("run_e2e.validate_netlist", originals["validate_netlist"]))
        self._installed.append(("run_e2e.wire_summary", originals["wire_summary"]))
        self._installed.append(("run_e2e.verify_geometry", originals["verify_geometry"]))
        self._installed.append(("run_e2e.enumerate_crossings", originals["enumerate_crossings"]))
        self._installed.append(("run_e2e.validate_persistence", originals["validate_persistence"]))
        self._installed.append(("run_e2e.close", originals["close"]))

        # 模块级调用（resolution.build）与负向测试（negative_reg.run）
        self._orig_resolution_build = run_e2e.resolution.build
        run_e2e.resolution.build = self._wrap_resolution_build(self._orig_resolution_build)
        self._installed.append(("resolution.build", self._orig_resolution_build))
        self._orig_neg_run = negative_reg.run
        negative_reg.run = self._wrap_negative_run(self._orig_neg_run)
        self._installed.append(("negative_reg.run", self._orig_neg_run))
        self._orig_neg_gen = negative_reg.GEN
        negative_reg.GEN = self.run_dir / "neg_js"
        self._installed.append(("negative_reg.GEN", self._orig_neg_gen))

    def uninstall(self) -> None:
        run_e2e.resolution.build = self._orig_resolution_build
        negative_reg.run = self._orig_neg_run
        negative_reg.GEN = self._orig_neg_gen
        for name, original in self._installed:
            if name.startswith("run_e2e."):
                setattr(run_e2e, name.split(".", 1)[1], original)
        for name, original in self._const_originals.items():
            setattr(run_e2e, name, original)
        self._const_originals = {}
        self._installed = []

    # ------------------------------------------------------------ 包装实现
    def _wrap_generate_plan(self, orig: Callable[..., Any]):
        def wrapper(text: str, catalog: Any = None):
            self._begin("S1", {"input_sha256": _sha_text(text), "input_chars": len(text)})
            try:
                result = orig(text, catalog)
            except Exception as exc:  # noqa: BLE001
                self._fail("S1", exc)
                raise
            requirement = getattr(result, "requirement", None)
            try:
                requirement_dump = requirement.model_dump(mode="json") if requirement is not None else None
            except Exception:  # noqa: BLE001
                requirement_dump = {"repr": repr(requirement)}
            open_questions = list(getattr(requirement, "open_questions", None) or [])
            self._end(
                "S1",
                "UNKNOWN" if open_questions else "PASS",
                {
                    "input_sha256": getattr(result, "input_sha256", None),
                    "catalog_sha256": getattr(result, "catalog_sha256", None),
                    "open_questions": open_questions,
                    "requirement": requirement_dump,
                },
            )
            report = getattr(result, "report", None)
            verdict = getattr(report, "verdict", "UNKNOWN")
            checks = [
                {
                    "check_id": getattr(check, "check_id", None),
                    "status": getattr(check, "status", None),
                    "detail": getattr(check, "detail", None),
                }
                for check in (getattr(report, "checks", None) or [])
            ]
            self._begin("S3", {"source": "PipelineResult.report"})
            self._end(
                "S3",
                "PASS" if verdict == "PASS" else "FAIL",
                {
                    "verdict": verdict,
                    "checks": checks,
                    "plan_sha256": getattr(report, "plan_sha256", None),
                    "expected_netlist_sha256": getattr(report, "expected_netlist_sha256", None),
                },
            )
            return result

        return wrapper

    def _wrap_resolution_build(self, orig: Callable[..., Any]):
        def wrapper(requirement, component_plan, catalog, **kwargs):
            self._begin("S2", {"source": "resolution.build"})
            try:
                result = orig(requirement, component_plan, catalog, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._fail("S2", exc)
                raise
            status = str((result.get("stages") or {}).get("S2", "UNKNOWN"))
            if status not in ("PASS", "FAIL", "UNKNOWN"):
                status = "UNKNOWN"
            self._end(
                "S2",
                status,
                {
                    "stages": result.get("stages"),
                    "criticalUnknown": result.get("criticalUnknown"),
                    "criticalFailed": result.get("criticalFailed"),
                    "summary": result.get("summary"),
                    "s2Records": [r for r in (result.get("records") or []) if r.get("stage") == "S2"],
                },
            )
            return result

        return wrapper

    def _wrap_write_artifacts(self, orig: Callable[..., Any]):
        def wrapper(result, out):
            self._begin("S4", {"plan_artifacts_dir": _relative(out)})
            try:
                hashes = orig(result, out)
            except Exception as exc:  # noqa: BLE001
                self._fail("S4", exc)
                raise
            self._end(
                "S4",
                "PASS",
                {
                    "artifactHashes": hashes,
                    "plan_sha256": getattr(getattr(result, "report", None), "plan_sha256", None),
                    "expected_netlist_sha256": getattr(
                        getattr(result, "report", None), "expected_netlist_sha256", None
                    ),
                },
            )
            return hashes

        return wrapper

    def _wrap_build_specs(self, orig: Callable[..., Any]):
        def wrapper(component_plan, catalog):
            self._ensure("S5", {"phase": "component_binding"})
            try:
                specs = orig(component_plan, catalog)
            except Exception as exc:  # noqa: BLE001
                self._step("S5", "component_binding", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S5", exc)
                raise
            self.specs = specs
            self._step(
                "S5",
                "component_binding",
                "PASS",
                {
                    "specs": [spec.to_js() for spec in specs],
                    "count": len(specs),
                    "bindingRule": "library device_uuid + canonical library name (R7)",
                },
            )
            return specs

        return wrapper

    def _wrap_create_project(self, orig: Callable[..., Any]):
        def wrapper(cli, name, **kwargs):
            self._ensure("S5", {"phase": "engineering_objects"})
            try:
                project = orig(cli, self.project_name, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S5", "create_project", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S5", exc)
                raise
            self._step(
                "S5",
                "create_project",
                "PASS",
                {
                    "requested_name": name,
                    "project_name": project.name,
                    "project_uuid": project.project_id,
                    "eprj3": str(project.eprj3).replace("\\", "/"),
                    "eprj3_exists": project.eprj3.exists(),
                    "eprj3_sha256": sha256_file(project.eprj3) if project.eprj3.exists() else None,
                    "session_id": project.session_id,
                },
            )
            return project

        return wrapper

    def _wrap_schematic(self, orig: Callable[..., Any]):
        def wrapper(cli, project, **kwargs):
            self._ensure("S5")
            try:
                updated = orig(cli, project, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S5", "ensure_schematic_page", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S5", exc)
                raise
            self._step(
                "S5",
                "ensure_schematic_page",
                "PASS",
                {
                    "schematic_name": updated.schematic_name,
                    "schematic_uuid": updated.schematic_uuid,
                    "page_name": updated.page_name,
                    "page_uuid": updated.page_uuid,
                },
            )
            return updated

        return wrapper

    def _wrap_place_all(self, orig: Callable[..., Any]):
        def wrapper(cli, project, specs, **kwargs):
            self._ensure("S5", {"phase": "engineering_objects"})
            try:
                placement = orig(cli, project, specs, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S5", "place_all", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S5", exc)
                raise
            self.placement = placement
            components = placement.get("components") or []
            pins = sum(len(comp.get("pins") or []) for comp in components)
            summary = []
            for comp in components:
                detail = comp.get("detail") or {}
                summary.append(
                    {
                        "refdes": comp.get("refdes"),
                        "primitiveId": detail.get("primitiveId"),
                        "x": detail.get("x"),
                        "y": detail.get("y"),
                        "rotation": detail.get("rotation"),
                        "mirror": detail.get("mirror"),
                        "pinCount": len(comp.get("pins") or []),
                        "verification": comp.get("verification"),
                    }
                )
            ok = len(components) == 7 and pins == 20
            self._step(
                "S5",
                "place_all",
                "PASS" if ok else "FAIL",
                {"componentCount": len(components), "pinCount": pins, "components": summary},
            )
            self._end("S5", "PASS" if ok else "FAIL", {"componentCount": len(components), "pinCount": pins})
            return placement

        return wrapper

    def _wrap_plan_wires(self, orig: Callable[..., Any]):
        def wrapper(netlist_plan, components):
            self._ensure("S6", {"phase": "geometry_and_wiring"})
            try:
                plan = orig(netlist_plan, components)
            except Exception as exc:  # noqa: BLE001
                self._step("S6", "plan_wires", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S6", exc)
                raise
            self.wire_plan = plan
            self._step(
                "S6",
                "plan_wires",
                "PASS",
                {
                    "nets": len(plan.get("nets") or []),
                    "plannedPaths": sum(
                        len(route.get("paths") or []) for route in plan.get("routes") or []
                    ),
                    "precheckOk": bool((plan.get("precheck") or {}).get("ok")),
                },
            )
            return plan

        return wrapper

    def _wrap_create_wires(self, orig: Callable[..., Any]):
        def wrapper(cli, project, wire_plan, **kwargs):
            self._ensure("S6")
            try:
                record = orig(cli, project, wire_plan, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S6", "create_wires", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S6", exc)
                raise
            self.wire_record = record
            self._step(
                "S6",
                "create_wires",
                "PASS",
                {
                    "plannedSegments": record.get("plannedSegments"),
                    "plannedPaths": record.get("plannedPaths"),
                    "actualWireGroups": record.get("actualWireGroups"),
                    "nets": [
                        {
                            "net": n.get("net"),
                            "paths": len(n.get("paths") or []),
                            "groupIds": sorted(set(n.get("groupIds") or [])),
                        }
                        for n in record.get("nets") or []
                    ],
                },
            )
            return record

        return wrapper

    def _wrap_save(self, orig: Callable[..., Any]):
        def wrapper(cli, project, **kwargs):
            self._ensure("S6")
            esch2 = project.eprj3.parent / "sch" / str(project.schematic_name) / f"{project.page_name}.esch2"
            before = {
                "eprj3": sha256_file(project.eprj3) if project.eprj3.exists() else None,
                "esch2": sha256_file(esch2) if esch2.exists() else None,
            }
            try:
                result = orig(cli, project, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S6", "save", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S6", exc)
                raise
            after = {
                "eprj3": sha256_file(project.eprj3) if project.eprj3.exists() else None,
                "esch2": sha256_file(esch2) if esch2.exists() else None,
            }
            self.save_info = {"before": before, "after": after, "esch2": str(esch2).replace("\\", "/")}
            ok = bool(result.get("ok")) and esch2.exists()
            self._step("S6", "save", "PASS" if ok else "FAIL", {"before": before, "after": after, "esch2_exists": esch2.exists(), "result": result})
            self._end("S6", "PASS" if ok else "FAIL")
            return result

        return wrapper

    def _wrap_validate_netlist(self, orig: Callable[..., Any]):
        def wrapper(cli, project, expected_plan, **kwargs):
            self.netlist_calls += 1
            first = self.netlist_calls == 1
            stage = "S7" if first else "S9"
            if first:
                self._ensure("S7", {"phase": "actual_netlist_validation"})
            else:
                self._ensure("S9", {"phase": "persistence"})
            try:
                result = orig(cli, project, expected_plan, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step(stage, "validate_netlist", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail(stage, exc)
                raise
            actual = result.get("actual") or {}
            comparison = result.get("comparison") or {}
            if first:
                self.net_actual = actual
                self.comparison = comparison
            else:
                self.net_after = actual
            self._step(
                stage,
                "validate_netlist",
                "PASS" if comparison.get("pass") else "FAIL",
                {
                    "readMethod": actual.get("readMethod"),
                    "netCount": len(actual.get("nets") or {}),
                    "pinCount": len(actual.get("pinToNet") or {}),
                    "crossCheck": actual.get("crossCheck"),
                    "summary": comparison.get("summary"),
                    "pass": comparison.get("pass"),
                    "rawHashes": actual.get("rawHashes"),
                    "nets": actual.get("nets"),
                },
            )
            if not first:
                identical = (
                    {k: set(v) for k, v in (self.net_actual or {}).get("nets", {}).items()}
                    == {k: set(v) for k, v in (actual.get("nets") or {}).items()}
                    and (self.net_actual or {}).get("pinToNet") == actual.get("pinToNet")
                )
                self._step("S9", "netlist_before_after_compare", "PASS" if identical else "FAIL", {"identical": identical})
            return result

        return wrapper

    def _wrap_wire_summary(self, orig: Callable[..., Any]):
        def wrapper(esch2, wires):
            self._wire_summary_calls += 1
            stage = "S7" if self._wire_summary_calls == 1 else "S9"
            stats = orig(esch2, wires)
            if stage == "S7":
                self.wire_stats = stats
            else:
                self.wire_stats_after = stats
            if stage in self._open:
                self._step(stage, f"wire_summary_{self._wire_summary_calls}", "PASS" if stats.get("ok") else "FAIL", stats)
            return stats

        return wrapper

    def _wrap_geometry(self, orig: Callable[..., Any]):
        def wrapper(wire_plan, components, esch2, wires):
            try:
                geometry = orig(wire_plan, components, esch2, wires)
            except Exception as exc:  # noqa: BLE001
                self._step("S7", "verify_geometry", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S7", exc)
                raise
            self.geometry = geometry
            self._step("S7", "verify_geometry", "PASS" if geometry.get("ok") else "FAIL", geometry)
            return geometry

        return wrapper

    def _wrap_crossings(self, orig: Callable[..., Any]):
        def wrapper(esch2, wires, actual_nets, expected=None):
            try:
                crossings = orig(esch2, wires, actual_nets, expected)
            except Exception as exc:  # noqa: BLE001
                self._step("S7", "enumerate_crossings", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S7", exc)
                raise
            self.crossings = crossings
            self._step(
                "S7",
                "enumerate_crossings",
                "PASS" if crossings.get("verdict") == "PASS" else "FAIL",
                {
                    "verdict": crossings.get("verdict"),
                    "crossingCount": crossings.get("crossingCount"),
                    "endpointContacts": crossings.get("endpointContacts"),
                    "expectedCrossings": crossings.get("expectedCrossings"),
                },
            )
            base = run_e2e.reg5_data.BASELINE
            actual = self.net_actual or {}
            comparison = self.comparison or {}
            geometry = self.geometry or {}
            stats = self.wire_stats or {}
            l1 = (
                len(actual.get("nets") or {}) == base["netCount"]
                and len(actual.get("pinToNet") or {}) == base["netPinCount"]
                and bool((actual.get("crossCheck") or {}).get("jlc_vs_protel_identical"))
            )
            l2 = bool(comparison.get("pass")) and all(
                value == 0 for value in (comparison.get("summary") or {}).values()
            )
            l3 = (
                bool(stats.get("ok"))
                and stats.get("lineRecordCount") == base["lineCount"]
                and stats.get("lineGroupCount") == base["wireGroupCount"]
                and stats.get("diagonalCount") == 0
                and bool(geometry.get("ok"))
                and crossings.get("verdict") == "PASS"
                and not crossings.get("endpointContacts")
                and crossings.get("crossingCount") == base["crossingCount"]
            )
            ok = l1 and l2 and l3
            self._end("S7", "PASS" if ok else "FAIL", {"L1": l1, "L2": l2, "L3": l3})
            return crossings

        return wrapper

    def _wrap_persistence(self, orig: Callable[..., Any]):
        def wrapper(cli, project, designators, primitive_ids, **kwargs):
            self._ensure("S9", {"phase": "persistence"})
            try:
                result = orig(cli, project, designators, primitive_ids, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S9", "validate_persistence", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S9", exc)
                raise
            self.persistence = result
            self._step(
                "S9",
                "validate_persistence",
                "PASS" if result.get("ok") else "FAIL",
                {
                    "identical": (result.get("diff") or {}).get("identical"),
                    "componentsIdentical": (result.get("diff") or {}).get("componentsIdentical"),
                    "wiresIdentical": ((result.get("diff") or {}).get("wires") or {}).get("identical"),
                    "hashesBefore": result.get("hashesBefore"),
                    "hashesAfter": result.get("hashesAfter"),
                    "fileChanged": (result.get("diff") or {}).get("fileChanged"),
                },
            )
            return result

        return wrapper

    def _wrap_close(self, orig: Callable[..., Any]):
        def wrapper(cli, project, **kwargs):
            if "S9" not in self._open:
                return orig(cli, project, **kwargs)
            try:
                result = orig(cli, project, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S9", "close_reopened_project", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S9", exc)
                raise
            persist_ok = bool((self.persistence or {}).get("ok"))
            net_ok = bool((self.net_after or {}).get("nets"))
            stats_ok = bool((self.wire_stats_after or {}).get("ok"))
            before = (self.wire_stats or {}).get("lineRecordCount")
            after = (self.wire_stats_after or {}).get("lineRecordCount")
            self._step(
                "S9",
                "close_reopened_project",
                "PASS",
                {
                    "persistenceOk": persist_ok,
                    "netlistAfterRead": net_ok,
                    "lineCountBefore": before,
                    "lineCountAfter": after,
                    "lineCountStable": before == after,
                },
            )
            self._end("S9", "PASS" if (persist_ok and net_ok and stats_ok and before == after) else "FAIL")
            return result

        return wrapper

    def _wrap_negative_run(self, orig: Callable[..., Any]):
        def wrapper(cli, base_eprj3, esch2, schematic, netlist_plan, work_root, **kwargs):
            self._begin("S8", {"phase": "negative_tests", "baseProject": str(base_eprj3).replace("\\", "/")})
            try:
                report = orig(cli, base_eprj3, esch2, schematic, netlist_plan, work_root, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self._step("S8", "negative_tests", "FAIL", {"error": f"{type(exc).__name__}: {exc}"})
                self._fail("S8", exc)
                raise
            self.negative = report
            summary = report.get("summary") or {}
            self._step(
                "S8",
                "negative_tests",
                "PASS" if summary.get("pass") else "FAIL",
                {
                    "summary": summary,
                    "originalTouched": report.get("originalTouched"),
                    "originalUnchanged": report.get("originalUnchanged"),
                    "cases": [
                        {
                            "id": case.get("id"),
                            "title": case.get("title"),
                            "expectedCodes": case.get("expectedCodes"),
                            "detectedCodes": case.get("detectedCodes"),
                            "pass": case.get("pass"),
                            "copyPath": case.get("copyPath"),
                        }
                        for case in report.get("cases") or []
                    ],
                },
            )
            self._end("S8", "PASS" if summary.get("pass") else "FAIL", {"summary": summary})
            return report

        return wrapper

    # ------------------------------------------------------------ S0 前导
    def prelude(
        self,
        *,
        input_path: Path,
        input_text: str,
        environment: dict[str, Any],
        pre_snapshot: dict[str, Any],
        catalog_path: Path,
        catalog_sha256: str | None,
        project_name: str,
        run_id: str,
    ) -> None:
        self._begin("S0", {"phase": "requirement_source_and_environment"})
        self._step(
            "S0",
            "requirement_source",
            "PASS",
            {
                "input_path": _relative(input_path),
                "input_sha256": _sha_text(input_text),
                "input_chars": len(input_text),
                "source": "scripts/m3_1/cases/555_led_blinker_zh.txt (frozen M3.1 case, read-only)",
                "input_text": input_text,
            },
        )
        self._step(
            "S0",
            "environment",
            "PASS",
            {
                "os": environment.get("os"),
                "python": environment.get("python"),
                "edaExecutable": environment.get("edaExecutable"),
                "edaVersion": environment.get("edaVersion"),
                "m3_4RecordedEdaVersion": "JLCEDA Pro 4.1.126.e878aa07",
            },
        )
        self._step(
            "S0",
            "catalog",
            "PASS",
            {"catalog_path": _relative(catalog_path), "catalog_sha256": catalog_sha256},
        )
        self._step(
            "S0",
            "pre_run_frozen_snapshot",
            "PASS",
            {
                "captured_at": pre_snapshot.get("captured_at"),
                "file_counts": pre_snapshot.get("file_counts"),
                "git_head": pre_snapshot.get("git_head"),
            },
        )
        self._step(
            "S0",
            "run_identity",
            "PASS",
            {"run_id": run_id, "project_name": project_name, "mode": "batch", "real_eda_run": True,
             "eda_invoke_timeout_ms": EDA_INVOKE_TIMEOUT_MS,
             "cli_bridge": "scripts/m4_1_1/cli.py -> scripts/m3_0/cli.py",
             "cli_log_dir": _relative(self.log_dir) if hasattr(self, "log_dir") else None},
        )
        self._end("S0", "PASS")


# --------------------------------------------------------------------- 主流程
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="M4.1.1 traced real EDA end-to-end runner")
    parser.add_argument("--run-dir", default=None)
    parser.add_argument("--project-name", default=None)
    parser.add_argument("--fsync", action="store_true")
    args = parser.parse_args(argv)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"M4_1_1_Run_{stamp}"
    project_name = args.project_name or f"M4_1_1_Trace_Integration_{stamp}"
    run_dir = Path(args.run_dir) if args.run_dir else HERE / "out" / run_id
    log_dir = run_dir / "cli_logs"
    work_dir = run_dir / "work"
    plan_dir = run_dir / "plan"
    for directory in (run_dir, log_dir, work_dir, plan_dir):
        directory.mkdir(parents=True, exist_ok=True)
    os.environ["M4_1_1_LOG_DIR"] = str(log_dir)

    recorder = TraceRecorder(run_id=run_id, run_root=run_dir, fsync=bool(args.fsync))
    hooks = TraceHooks(
        recorder,
        project_name=project_name,
        run_dir=run_dir,
        log_dir=log_dir,
        work_dir=work_dir,
        plan_dir=plan_dir,
    )

    pre_snapshot = frozen_snapshot()
    environment = _environment()
    text = run_e2e.INPUT_PATH.read_text(encoding="utf-8")
    catalog = run_e2e.load_catalog()
    hooks.prelude(
        input_path=run_e2e.INPUT_PATH,
        input_text=text,
        environment=environment,
        pre_snapshot=pre_snapshot,
        catalog_path=run_e2e.CATALOG_PATH,
        catalog_sha256=getattr(catalog, "file_sha256", None),
        project_name=project_name,
        run_id=run_id,
    )

    namespace = argparse.Namespace(interactive=False)
    cli = TracingEdaCli(cli_path=HERE / "cli.py", cwd=ROOT, timeout=600.0, tracer=hooks)
    hooks.install()
    started = datetime.now(timezone.utc)
    state: dict[str, Any]
    try:
        state = run_e2e.run(namespace, cli)
    except Exception as exc:  # noqa: BLE001
        hooks.fail_open(exc)
        state = {
            "runId": run_id,
            "mode": "batch",
            "stages": {},
            "finalStatus": getattr(exc, "terminal_state", "EXECUTION_FAILED"),
            "blockingReasons": [f"{type(exc).__name__}: {exc}"],
            "error": f"{type(exc).__name__}: {exc}",
            "details": getattr(exc, "details", None),
            "traceback": traceback.format_exc(),
        }
    else:
        hooks.finalize_open(status="UNKNOWN", reason="run returned before stage completion")
    finally:
        hooks.uninstall()
    ended = datetime.now(timezone.utc)
    hooks.mark_missing_skipped(state)
    post_snapshot = frozen_snapshot()

    manifest = build_manifest(
        state,
        namespace,
        cli,
        started,
        ended,
        pre_snapshot,
        post_snapshot,
        environment,
        _git(),
    )
    manifest["trace"] = recorder.manifest_fragment()
    manifest["errorTraceback"] = state.get("traceback")
    manifest["runtime"] = {
        "cli_bridge": "scripts/m4_1_1/cli.py -> scripts/m3_0/cli.py",
        "cli_log_dir": str(log_dir).replace("\\", "/"),
        "eda_invoke_timeout_ms": EDA_INVOKE_TIMEOUT_MS,
        "output_dir": str(run_dir).replace("\\", "/"),
        "real_eda_run": True,
        "simulated": False,
    }
    manifest["m4_1_1"] = {
        "schema": "M4.1.1.RealRun.v1",
        "run_id": run_id,
        "project_name": project_name,
        "project_uuid": (state.get("project") or {}).get("project_id"),
        "project_path": (state.get("project") or {}).get("eprj3"),
        "real_eda_run": True,
        "simulated": False,
        "output_dir": str(run_dir).replace("\\", "/"),
        "cli_log_dir": str(log_dir).replace("\\", "/"),
        "adapter": "scripts/m4_1_1/traced_e2e.py (runtime wrappers; scripts/m3_4 unchanged)",
        "eda_calls_recorded": len(hooks.cli_calls),
        "stage_attempts": dict(hooks._attempts),
        "stage_order": list(hooks.stage_order),
    }
    manifest["frozenIntegrity"] = {
        "before": pre_snapshot,
        "after": post_snapshot,
        "unchanged": frozen_fingerprint(pre_snapshot) == frozen_fingerprint(post_snapshot),
    }
    manifest["delivery"] = {
        "path": str(run_dir / "delivery_check.json"),
        "data": state.get("delivery"),
    }
    (run_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    summary = {
        "run_id": run_id,
        "project_name": project_name,
        "project_uuid": (state.get("project") or {}).get("project_id"),
        "status": state.get("finalStatus"),
        "electricalConnectivity": state.get("electricalConnectivity"),
        "parameterValidation": state.get("parameterValidation"),
        "stages": state.get("stages"),
        "blockingReasons": state.get("blockingReasons"),
        "trace_status": recorder.trace_status,
        "events_written": recorder.events_written,
        "real_eda_calls": len(hooks.cli_calls),
        "frozen_unchanged": frozen_fingerprint(pre_snapshot) == frozen_fingerprint(post_snapshot),
        "history_hashes_unchanged": (manifest.get("historyHashes") or {}).get("unchanged"),
        "output_dir": str(run_dir).replace("\\", "/"),
        "trace_path": str(recorder.trace_path).replace("\\", "/"),
    }
    (run_dir / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    trace_status = recorder.finalize()
    if frozen_fingerprint(pre_snapshot) != frozen_fingerprint(post_snapshot):
        return 1
    if trace_status != "COMPLETE":
        return 3
    if state.get("finalStatus") == "PASS":
        return 0
    if state.get("finalStatus") == "NEEDS_INPUT":
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
