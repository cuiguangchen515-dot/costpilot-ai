"""ngspice 执行器：探测、运行、保存原始证据、分析结果。

没有可用的 ngspice 时返回 BLOCKED，并写明原因；不伪造任何仿真结果。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .analysis import analyze_case
from .models import (
    SPICE_ENGINE_VERSION,
    Measurement,
    SimulationBundle,
    SimulationCase,
    SimulationResult,
)

ENGINE = "ngspice"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def find_ngspice() -> Path | None:
    env = os.environ.get("NGSPICE_BIN")
    if env:
        candidate = Path(env)
        if candidate.is_file():
            return candidate
    which = shutil.which("ngspice_con") or shutil.which("ngspice")
    if which:
        return Path(which)
    # 在用户工具目录内递归查找（仅限已知目录，避免全盘扫描）。
    tools = Path.home() / ".costpilot-tools"
    if tools.exists():
        for candidate in tools.rglob("ngspice_con.exe"):
            return candidate
        for candidate in tools.rglob("ngspice.exe"):
            return candidate
    return None


def ngspice_version(executable: Path) -> str:
    try:
        proc = subprocess.run(
            [str(executable), "-v"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "UNKNOWN"
    text = (proc.stdout or "") + (proc.stderr or "")
    for line in text.splitlines():
        if "ngspice-" in line:
            return line.strip().strip("* ").split(":")[0].strip()
    return "UNKNOWN"


def _status_from_measurements(measurements: list[Measurement]) -> str:
    if any(m.status == "FAIL" for m in measurements):
        return "FAIL"
    if any(m.status == "UNKNOWN" for m in measurements):
        return "VALIDATION_FAILED"
    return "PASS"


def run_case(
    case: SimulationCase,
    workdir: Path,
    executable: Path | None = None,
) -> SimulationResult:
    workdir.mkdir(parents=True, exist_ok=True)
    netlist_path = workdir / "circuit.cir"
    netlist_path.write_text(case.netlist, encoding="utf-8")
    started = _utc_now()
    t0 = time.perf_counter()

    if executable is None:
        executable = find_ngspice()
    if executable is None:
        return SimulationResult(
            case_id=case.case_id,
            title=case.title,
            analysis=case.analysis,
            status="BLOCKED",
            engine_version="UNKNOWN",
            netlist_sha256=case.netlist_sha256(),
            models=case.models,
            run_parameters=case.run_parameters,
            failure_reason="未找到 ngspice 可执行文件；请设置 NGSPICE_BIN 或安装 ngspice。",
            started_at=started,
            finished_at=_utc_now(),
            duration_s=time.perf_counter() - t0,
            artifacts={"netlist": "circuit.cir"},
            notes=case.notes,
        )

    log_path = workdir / "ngspice.log"
    command = [str(executable), "-b", "-o", "ngspice.log", "circuit.cir"]
    try:
        proc = subprocess.run(
            command,
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=300,
        )
        returncode = proc.returncode
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        return SimulationResult(
            case_id=case.case_id,
            title=case.title,
            analysis=case.analysis,
            status="EXECUTION_FAILED",
            engine_version=ngspice_version(executable),
            command=command,
            netlist_sha256=case.netlist_sha256(),
            models=case.models,
            run_parameters=case.run_parameters,
            failure_reason=f"ngspice 执行超时：{exc}",
            started_at=started,
            finished_at=_utc_now(),
            duration_s=time.perf_counter() - t0,
            artifacts={"netlist": "circuit.cir"},
            notes=case.notes,
        )
    except OSError as exc:
        return SimulationResult(
            case_id=case.case_id,
            title=case.title,
            analysis=case.analysis,
            status="EXECUTION_FAILED",
            engine_version="UNKNOWN",
            command=command,
            netlist_sha256=case.netlist_sha256(),
            models=case.models,
            run_parameters=case.run_parameters,
            failure_reason=f"无法启动 ngspice：{exc}",
            started_at=started,
            finished_at=_utc_now(),
            duration_s=time.perf_counter() - t0,
            artifacts={"netlist": "circuit.cir"},
            notes=case.notes,
        )

    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    combined = (stdout + "\n" + stderr + "\n" + log_text).lower()
    artefacts = {"netlist": "circuit.cir"}
    for csv_file in sorted(workdir.glob("*.csv")):
        artefacts[csv_file.stem] = csv_file.name
    if log_path.exists():
        artefacts["log"] = "ngspice.log"

    error_markers = ("error", "fatal", "singular matrix", "timestep too small")
    has_error = any(marker in combined for marker in error_markers)
    if returncode != 0 or has_error:
        excerpt = "\n".join(
            line for line in log_text.splitlines()
            if any(marker in line.lower() for marker in error_markers)
        )[:2000]
        return SimulationResult(
            case_id=case.case_id,
            title=case.title,
            analysis=case.analysis,
            status="EXECUTION_FAILED",
            engine_version=ngspice_version(executable),
            command=command,
            netlist_sha256=case.netlist_sha256(),
            models=case.models,
            run_parameters=case.run_parameters,
            raw_stdout=stdout[-4000:],
            raw_stderr=stderr[-4000:],
            log_excerpt=excerpt,
            failure_reason=f"ngspice 返回码 {returncode}；日志包含错误标记。",
            started_at=started,
            finished_at=_utc_now(),
            duration_s=time.perf_counter() - t0,
            artifacts=artefacts,
            notes=case.notes,
        )

    measurements = analyze_case(case, workdir)
    status = _status_from_measurements(measurements)
    return SimulationResult(
        case_id=case.case_id,
        title=case.title,
        analysis=case.analysis,
        status=status,  # type: ignore[arg-type]
        engine_version=ngspice_version(executable),
        command=command,
        netlist_sha256=case.netlist_sha256(),
        models=case.models,
        run_parameters=case.run_parameters,
        measurements=measurements,
        raw_stdout=stdout[-4000:],
        raw_stderr=stderr[-4000:],
        log_excerpt="\n".join(log_text.splitlines()[-30:])[:2000],
        started_at=started,
        finished_at=_utc_now(),
        duration_s=time.perf_counter() - t0,
        artifacts=artefacts,
        notes=case.notes,
    )


def run_all(
    cases: list[SimulationCase],
    root: Path,
    executable: Path | None = None,
) -> SimulationBundle:
    if executable is None:
        executable = find_ngspice()
    results: list[SimulationResult] = []
    for case in cases:
        results.append(run_case(case, root / case.case_id, executable))
    summary: dict[str, int] = {}
    for result in results:
        summary[result.status] = summary.get(result.status, 0) + 1
    return SimulationBundle(results=results, summary=summary)


__all__ = [
    "ENGINE",
    "SPICE_ENGINE_VERSION",
    "find_ngspice",
    "ngspice_version",
    "run_all",
    "run_case",
]
