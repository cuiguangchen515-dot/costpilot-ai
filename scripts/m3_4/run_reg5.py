"""M3.4 REG-5：在独立新工程上执行五模块，并与 M3.2 基线逐项比对。

纪律：
  - 新建 ``M3_4_Regression_<ts>``，绝不复制或修改 M3.2 工程；
  - 只调用真实 EDA API；
  - M3.2/M3.3 历史目录与 M3.2 工程文件在运行前后做 SHA256 复核；
  - 任一基线项不一致即判定 FAIL，并保留差异证据。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from app.execution import (  # noqa: E402
    ComponentSpec,
    EdaCli,
    PROJECT_ROOT,
    close,
    create_project,
    create_wires,
    ensure_schematic_page,
    enumerate_crossings,
    open_project,
    place_all,
    plan_wires,
    save,
    sha256_file,
    validate_netlist,
    validate_persistence,
    verify_geometry,
    wire_summary,
    write_json,
)

import reg5_data  # noqa: E402

OUT = HERE / "out"
WORK = OUT / "reg5_work"
NETLIST_PLAN = ROOT / "scripts" / "m3_1" / "out" / "run1" / "netlist_plan.json"
BASELINE_PLACEMENT = ROOT / "scripts" / "m3_2" / "out" / "placement_snapshot.json"
BASELINE_PINS = ROOT / "scripts" / "m3_2" / "out" / "pin_snapshot.json"
M3_2_PROJECT = ROOT / "local" / "eda" / "baseline"
M3_2_EPRJ3 = M3_2_PROJECT / "baseline.eprj3"
M3_2_ESCH2 = M3_2_PROJECT / "sch" / "Schematic2" / "P1.esch2"


def hash_tree(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        result[str(path.relative_to(root))] = sha256_file(path)
    return result


def history_hashes() -> dict[str, Any]:
    return {
        "scripts/m3_2": hash_tree(ROOT / "scripts" / "m3_2"),
        "scripts/m3_3": hash_tree(ROOT / "scripts" / "m3_3"),
        "m3_2_project": {name: sha256_file(path) for name, path in {
            "eprj3": M3_2_EPRJ3, "esch2": M3_2_ESCH2,
        }.items() if path.exists()},
    }


def git_snapshot() -> dict[str, Any]:
    def run(*args: str) -> str:
        proc = subprocess.run(list(args), cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.stdout

    return {
        "status": run("git", "status", "--porcelain=v1").splitlines(),
        "diffStat": run("git", "diff", "--stat").splitlines(),
        "head": run("git", "rev-parse", "--short", "HEAD").strip(),
    }


def _compare_components(baseline: dict[str, Any], actual: list[dict[str, Any]]) -> dict[str, Any]:
    base = {c["refdes"]: c for c in baseline.get("components") or []}
    act = {c["refdes"]: c for c in actual}
    items: list[dict[str, Any]] = []
    ok = set(base) == set(act)
    for ref in sorted(set(base) | set(act)):
        b, a = base.get(ref), act.get(ref)
        if not b or not a:
            items.append({"refdes": ref, "match": False, "baseline": b, "actual": a})
            ok = False
            continue
        detail = a.get("detail") or {}
        verify = a.get("verification") or {}
        anchor = b.get("anchor") or {}
        checks = {
            "libraryDeviceUuid": verify.get("libraryDeviceUuid") == b.get("libraryDeviceUuid"),
            "libraryDeviceName": verify.get("libraryDeviceName") == b.get("libraryDeviceName"),
            "symbolUuid": verify.get("symbolUuid") == b.get("symbolUuid"),
            "footprintUuid": verify.get("footprintUuid") == b.get("footprintUuid"),
            "supplierPart": verify.get("supplierPart") == b.get("supplierPart"),
            "x": (detail.get("x"), detail.get("y"), detail.get("rotation"), detail.get("mirror"))
            == (anchor.get("x"), anchor.get("y"), anchor.get("rotation"), anchor.get("mirror")),
            "value": (detail.get("properties") or {}).get("Value") == b.get("value"),
        }
        match = all(checks.values())
        ok = ok and match
        items.append({
            "refdes": ref, "match": match, "checks": checks,
            "baseline": {
                "deviceUuid": b.get("libraryDeviceUuid"), "deviceName": b.get("libraryDeviceName"),
                "symbolUuid": b.get("symbolUuid"), "footprintUuid": b.get("footprintUuid"),
                "supplierPart": b.get("supplierPart"), "anchor": anchor, "value": b.get("value"),
            },
            "actual": {
                "deviceUuid": verify.get("libraryDeviceUuid"), "deviceName": verify.get("libraryDeviceName"),
                "symbolUuid": verify.get("symbolUuid"), "footprintUuid": verify.get("footprintUuid"),
                "supplierPart": verify.get("supplierPart"),
                "anchor": {"x": detail.get("x"), "y": detail.get("y"), "rotation": detail.get("rotation"), "mirror": detail.get("mirror")},
                "value": (detail.get("properties") or {}).get("Value"),
            },
        })
    return {"match": ok, "count": {"baseline": len(base), "actual": len(act)}, "components": items}


def _compare_pins(baseline: dict[str, Any], actual_components: list[dict[str, Any]]) -> dict[str, Any]:
    base = (baseline.get("pins") or {})
    act = {
        c["refdes"]: {str(p["pinNumber"]): {"name": p.get("pinName"), "x": p.get("x"), "y": p.get("y")} for p in c.get("pins") or []}
        for c in actual_components
    }
    items: list[dict[str, Any]] = []
    ok = set(base) == set(act)
    base_count = sum(len(v) for v in base.values())
    act_count = sum(len(v) for v in act.values())
    ok = ok and base_count == act_count
    for ref in sorted(set(base) | set(act)):
        bmap, amap = base.get(ref) or {}, act.get(ref) or {}
        for num in sorted(set(bmap) | set(amap)):
            b = bmap.get(num) or {}
            a = amap.get(num) or {}
            match = (b.get("name"), b.get("x"), b.get("y")) == (a.get("name"), a.get("x"), a.get("y"))
            ok = ok and match
            items.append({"refdes": ref, "pin": num, "match": match, "baseline": b, "actual": a})
    return {"match": ok, "count": {"baseline": base_count, "actual": act_count}, "pins": items}


def _run(cli: EdaCli) -> dict[str, Any]:
    plan_data = json.loads(NETLIST_PLAN.read_text(encoding="utf-8"))
    name = f"M3_4_Regression_{int(time.time())}"
    report: dict[str, Any] = {
        "schema": "M3_4Reg5.v1",
        "runId": name,
        "projectRoot": str(PROJECT_ROOT),
        "expected": reg5_data.BASELINE,
        "steps": {},
    }

    project = create_project(cli, name, workdir=WORK, log_prefix="010")
    report["steps"]["createProject"] = project.to_dict()
    project = ensure_schematic_page(cli, project, schematic_name=reg5_data.SCHEMATIC_NAME, workdir=WORK, log_prefix="011")
    report["steps"]["createSchematic"] = project.to_dict()

    specs = [ComponentSpec.from_dict(spec) for spec in reg5_data.COMPONENT_SPECS]
    placement = place_all(cli, project, specs, workdir=WORK, log_prefix="020")
    report["steps"]["placement"] = {
        "ok": placement["ok"],
        "refdesOrder": placement["refdesOrder"],
        "components": placement["components"],
    }

    wire_plan = plan_wires(plan_data, placement["components"])
    write_json(OUT / "reg5_wire_plan.json", wire_plan)
    record = create_wires(cli, project, wire_plan, workdir=WORK, log_prefix="030")
    write_json(OUT / "reg5_wire_creation_record.json", record)
    report["steps"]["wireCreation"] = {
        "ok": record["ok"],
        "plannedPaths": record["plannedPaths"],
        "plannedSegments": record["plannedSegments"],
        "actualWireGroups": record["actualWireGroups"],
        "nets": [
            {"net": n["net"], "paths": len(n["paths"]), "groupIds": sorted(set(n["groupIds"]))}
            for n in record["nets"]
        ],
    }

    save(cli, project, workdir=WORK, log_prefix="031")
    esch2 = project.eprj3.parent / "sch" / str(project.schematic_name) / f"{project.page_name}.esch2"
    if not esch2.exists():
        raise RuntimeError(f"expected .esch2 not found after save: {esch2}")

    net = validate_netlist(cli, project, plan_data, workdir=WORK, log_prefix="040")
    write_json(OUT / "reg5_actual_netlist.json", net["actual"])
    write_json(OUT / "reg5_expected_vs_actual.json", net["comparison"])
    wires = net["actual"]["wires"]
    summary = wire_summary(esch2, wires)
    write_json(OUT / "reg5_wire_summary.json", summary)
    actual_sets = {k: set(v) for k, v in net["actual"]["nets"].items()}
    cross = enumerate_crossings(esch2, wires, actual_sets)
    write_json(OUT / "reg5_crossover.json", cross)
    geometry = verify_geometry(wire_plan, placement["components"], esch2, wires)
    write_json(OUT / "reg5_wire_geometry.json", geometry)
    report["steps"]["netlist"] = {
        "ok": net["ok"],
        "summary": net["comparison"]["summary"],
        "netCount": net["comparison"]["actualNetCount"],
        "pinCount": net["comparison"]["actualPinCount"],
        "crossCheck": net["actual"].get("crossCheck"),
    }
    report["steps"]["wires"] = summary
    report["steps"]["crossings"] = {
        "verdict": cross["verdict"],
        "crossingCount": cross["crossingCount"],
        "endpointContacts": len(cross["endpointContacts"]),
        "statuses": {c["id"]: c["status"] for c in cross["expectedCrossings"]},
    }
    report["steps"]["geometry"] = {"ok": geometry["ok"], **_geometry_rollup(geometry)}

    primitive_ids = {ref: rec["primitiveId"] for ref, rec in placement["byRefdes"].items()}
    designators = [spec.refdes for spec in specs]
    persist = validate_persistence(
        cli, project, designators, primitive_ids,
        workdir=WORK, esch2_path=esch2, log_prefix="050",
    )
    reopened = persist["project"]
    net_after = validate_netlist(cli, reopened, plan_data, workdir=WORK, log_prefix="060")
    summary_after = wire_summary(esch2, net_after["actual"]["wires"])
    net_identical = (
        {k: set(v) for k, v in net["actual"]["nets"].items()}
        == {k: set(v) for k, v in net_after["actual"]["nets"].items()}
        and net["actual"]["pinToNet"] == net_after["actual"]["pinToNet"]
    )
    report["steps"]["persistence"] = {
        "ok": persist["ok"],
        "identical": persist["diff"]["identical"],
        "structureIdentical": persist["diff"]["structure"]["identical"],
        "componentsIdentical": persist["diff"]["componentsIdentical"],
        "wiresIdentical": persist["diff"]["wires"]["identical"],
        "fileChanged": persist["diff"]["fileChanged"],
        "hashesBefore": persist["hashesBefore"],
        "hashesAfter": persist["hashesAfter"],
        "lineCountBefore": summary["lineRecordCount"],
        "lineCountAfter": summary_after["lineRecordCount"],
        "netlistIdentical": net_identical,
        "netlistAfter": {
            "netCount": len(net_after["actual"]["nets"]),
            "pinCount": len(net_after["actual"]["pinToNet"]),
            "pass": net_after["comparison"]["pass"],
        },
    }
    close(cli, reopened, log_prefix="070_close")

    baseline_pin = json.loads(BASELINE_PINS.read_text(encoding="utf-8"))
    baseline_placement = json.loads(BASELINE_PLACEMENT.read_text(encoding="utf-8"))
    components = _compare_components(baseline_placement, placement["components"])
    pins = _compare_pins(baseline_pin, placement["components"])
    report["steps"]["baselineComparison"] = {"components": components, "pins": pins}

    checks = {
        "componentCount7": len(placement["components"]) == reg5_data.BASELINE["componentCount"],
        "pinCount20": pins["count"]["actual"] == reg5_data.BASELINE["pinCount"],
        "componentIdentityGeometry": components["match"],
        "pinCoordinates": pins["match"],
        "wireGroups7": summary["lineGroupCount"] == reg5_data.BASELINE["wireGroupCount"]
        and summary["wireGroupCountViaApi"] == reg5_data.BASELINE["wireGroupCount"],
        "lineCount34": summary["lineRecordCount"] == reg5_data.BASELINE["lineCount"],
        "diagonal0": summary["diagonalCount"] == reg5_data.BASELINE["diagonalCount"],
        "geometryCovered": geometry["ok"],
        "crossings6": cross["crossingCount"] == reg5_data.BASELINE["crossingCount"],
        "crossingsNotConnected": cross["verdict"] == "PASS" and not cross["endpointContacts"],
        "netlist7x20": net["comparison"]["actualNetCount"] == reg5_data.BASELINE["netCount"]
        and net["comparison"]["actualPinCount"] == reg5_data.BASELINE["netPinCount"]
        and net["comparison"]["pass"],
        "reopenIdentical": persist["ok"] and net_identical,
    }
    report["checks"] = checks
    report["verdict"] = "PASS" if all(checks.values()) else "FAIL"

    report["diff"] = {
        "schema": "M3_4Reg5Diff.v1",
        "items": [
            {"item": "componentCount", "baseline": 7, "actual": len(placement["components"]), "match": checks["componentCount7"]},
            {"item": "pinCount", "baseline": 20, "actual": pins["count"]["actual"], "match": checks["pinCount20"]},
            {"item": "wireGroupCount", "baseline": 7, "actual": summary["lineGroupCount"], "match": checks["wireGroups7"]},
            {"item": "lineCount", "baseline": 34, "actual": summary["lineRecordCount"], "match": checks["lineCount34"]},
            {"item": "diagonalCount", "baseline": 0, "actual": summary["diagonalCount"], "match": checks["diagonal0"]},
            {"item": "crossingCount", "baseline": 6, "actual": cross["crossingCount"], "match": checks["crossings6"]},
            {"item": "netCount", "baseline": 7, "actual": net["comparison"]["actualNetCount"], "match": checks["netlist7x20"]},
            {"item": "netPinCount", "baseline": 20, "actual": net["comparison"]["actualPinCount"], "match": checks["netlist7x20"]},
            {"item": "reopenIdentical", "baseline": True, "actual": persist["ok"] and net_identical, "match": checks["reopenIdentical"]},
        ],
        "componentComparison": components,
        "pinComparison": pins,
        "netlistComparison": net["comparison"],
        "crossover": cross,
        "persistence": persist["diff"],
    }
    return report


def _geometry_rollup(geometry: dict[str, Any]) -> dict[str, Any]:
    nets = geometry.get("nets") or []
    return {
        "nets": len(nets),
        "plannedSegments": sum(n["plannedSegmentCount"] for n in nets),
        "actualLines": sum(n["actualLineCount"] for n in nets),
        "pinsOnWire": sum(1 for n in nets for p in n["pinChecks"] if p["on_actual_wire"]),
        "pinTotal": sum(len(n["pinChecks"]) for n in nets),
        "diagonals": sum(n["actualDiagonalCount"] for n in nets),
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    history_before = history_hashes()
    write_json(OUT / "reg5_history_hashes_before.json", history_before)
    cli = EdaCli(cli_path=HERE / "cli.py", cwd=ROOT, timeout=600.0)

    report: dict[str, Any]
    error: str | None = None
    try:
        report = _run(cli)
    except Exception as exc:  # 保留原始失败证据，不伪造成功
        error = f"{type(exc).__name__}: {exc}"
        report = {
            "schema": "M3_4Reg5.v1",
            "verdict": "EXECUTION_FAILED",
            "error": error,
            "details": getattr(exc, "details", None),
            "cliCalls": [r.to_dict() for r in cli.records],
        }

    history_after = history_hashes()
    write_json(OUT / "reg5_history_hashes_after.json", history_after)
    history_unchanged = history_before == history_after
    git = git_snapshot()

    report["historyHashes"] = {
        "before": history_before,
        "after": history_after,
        "unchanged": history_unchanged,
    }
    report["git"] = git
    if error is None:
        report["checks"]["historyUnchanged"] = history_unchanged
        if not history_unchanged:
            report["verdict"] = "FAIL"
    write_json(OUT / "reg5_report.json", report)
    if error is None and "diff" in report:
        write_json(OUT / "reg5_diff.json", report["diff"])
    write_json(OUT / "reg5_git_changes.json", git)

    summary = {
        "verdict": report.get("verdict"),
        "error": error,
        "runId": report.get("runId"),
        "checks": report.get("checks"),
        "historyUnchanged": history_unchanged,
        "output": str(OUT / "reg5_report.json"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if report.get("verdict") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
