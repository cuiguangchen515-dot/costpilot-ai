"""S8：N1–N4 负向测试，只在正式 M3.4 工程的独立副本上构造异常。

原工程全程只读；每个用例单独复制、单独打开、单独关闭。
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from app.execution import (
    EdaCli,
    ExecutionModuleError,
    build_actual,
    compare,
    expected_from_plan,
    render_template,
    sha256_file,
)

TEMPLATE = Path(__file__).resolve().parent / "probes" / "neg_construct.js"
GEN = Path(__file__).resolve().parent / "out" / "neg_js"

CASES: list[dict[str, Any]] = [
    {
        "id": "N1", "title": "人为短接 N_LED 与 GND", "mode": "bridge",
        "bridgePath": [350.0, -400.0, 350.0, -620.0], "expectedCodes": ["SHORT"],
    },
    {
        "id": "N2", "title": "人为断开 N_LED 网络（删除导线组）", "mode": "delete_net",
        "targetNet": "N_LED", "expectedCodes": ["OPEN"],
    },
    {
        "id": "N3", "title": "人为制造悬空引脚（删除 GND 导线组）", "mode": "delete_net",
        "targetNet": "GND", "expectedCodes": ["FLOATING"],
    },
    {
        "id": "N4", "title": "人为把 N_OUT 与 N_CTRL 错误合并", "mode": "bridge",
        "bridgePath": [480.0, -400.0, 480.0, -430.0, 720.0, -430.0, 720.0, -410.0],
        "expectedCodes": ["SHORT"],
    },
]


def _project_hashes(eprj3: Path, esch2: Path | None) -> dict[str, str]:
    paths = {"eprj3": eprj3}
    if esch2 is not None:
        paths["esch2"] = esch2
    return {name: sha256_file(p) for name, p in paths.items() if p.exists()}


def _render(case: dict[str, Any], schematic: str, path: Path) -> Path:
    return render_template(
        TEMPLATE,
        path,
        {
            "__SCHEMATIC__": schematic,
            "__MODE__": str(case["mode"]),
            "__CASE_ID__": str(case["id"]),
            "__TARGET_NET__": str(case.get("targetNet") or ""),
            "__BRIDGE_PATH__": json.dumps(case.get("bridgePath") or []),
        },
    )


def run(
    cli: EdaCli,
    base_eprj3: Path,
    esch2: Path | None,
    schematic: str,
    netlist_plan: dict[str, Any],
    work_root: Path,
    *,
    log_prefix: str = "080",
) -> dict[str, Any]:
    expected = expected_from_plan(netlist_plan)
    GEN.mkdir(parents=True, exist_ok=True)
    work_root.mkdir(parents=True, exist_ok=True)
    before = _project_hashes(base_eprj3, esch2)
    report: dict[str, Any] = {
        "schema": "M3_4Negative.v1",
        "baseProject": str(base_eprj3),
        "originalTouched": False,
        "originalHashesBefore": before,
        "cases": [],
        "summary": {"total": len(CASES), "detected": 0, "pass": False},
    }

    for case in CASES:
        entry: dict[str, Any] = {
            "id": case["id"], "title": case["title"], "mode": case["mode"],
            "construction": {k: v for k, v in case.items() if k not in ("id", "title", "expectedCodes")},
            "expectedCodes": case["expectedCodes"], "detectedCodes": [], "pass": False,
        }
        ts = time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"
        dest = work_root / f"M3_4_Neg_{case['id']}_{ts}"
        try:
            shutil.copytree(base_eprj3.parent, dest)
            copy_eprj3 = dest / base_eprj3.name
            entry["copyPath"] = str(copy_eprj3)
            js = _render(case, schematic, GEN / f"neg_{case['id']}.js")
            session = cli.open(copy_eprj3, log_name=f"{log_prefix}_{case['id']}_open")
            try:
                probe = cli.invoke(session, js, log_name=f"{log_prefix}_{case['id']}_invoke")
            finally:
                cli.close(session, log_name=f"{log_prefix}_{case['id']}_close")
            entry["probeOk"] = bool(probe.get("ok"))
            entry["operation"] = probe.get("operation")
            if not probe.get("ok"):
                entry["probeError"] = probe.get("error")
            actual = build_actual(probe)
            actual["project"] = {"path": str(copy_eprj3), "copyOf": str(base_eprj3)}
            comparison = compare(expected, {k: set(v) for k, v in actual["nets"].items()}, actual["pinToNet"])
            entry["actualNetCount"] = comparison["actualNetCount"]
            entry["compareSummary"] = comparison["summary"]
            entry["detectedCodes"] = [code for code, count in comparison["summary"].items() if count]
            entry["detected"] = {code: comparison["summary"].get(code, 0) for code in case["expectedCodes"]}
            entry["pass"] = bool(probe.get("ok")) and all(
                comparison["summary"].get(code, 0) > 0 for code in case["expectedCodes"]
            )
            entry["actualNets"] = actual["nets"]
            entry["comparison"] = comparison
        except Exception as exc:  # noqa: BLE001
            entry["error"] = f"{type(exc).__name__}: {exc}"
        report["cases"].append(entry)

    after = _project_hashes(base_eprj3, esch2)
    detected = sum(1 for c in report["cases"] if c.get("pass"))
    report["originalHashesAfter"] = after
    report["originalUnchanged"] = before == after
    report["summary"] = {
        "total": len(CASES),
        "detected": detected,
        "pass": detected == len(CASES) and before == after,
    }
    if before != after:
        raise ExecutionModuleError("negative tests modified the original project", {"before": before, "after": after})
    return report


__all__ = ["CASES", "run"]
