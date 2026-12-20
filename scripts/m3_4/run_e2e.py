"""M3.4 S0–S10 单命令端到端执行。

自然语言 → Requirement → ComponentPlan → NetlistPlan → 真实 EDA 工程
→ L1–L4 验证 → N1–N4 负向测试 → run_manifest。

C1 终止条件（E1）：
  C1 有效容量 UNKNOWN 不阻断独立的电气连通性验证，但整体终态必须 NEEDS_INPUT。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BACKEND = ROOT / "backend"
for p in (str(BACKEND), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.execution import (  # noqa: E402
    ComponentSpec,
    EdaCli,
    ExecutionModuleError,
    PROJECT_ROOT,
    UnsupportedError,
    close,
    create_project,
    create_wires,
    ensure_schematic_page,
    enumerate_crossings,
    place_all,
    plan_wires,
    read_json,
    save,
    sha256_file,
    validate_netlist,
    validate_persistence,
    verify_geometry,
    wire_summary,
    write_json,
)
from app.planning.library import CATALOG_PATH, load_catalog  # noqa: E402
from app.planning.pipeline import generate_plan, write_artifacts  # noqa: E402
from app.planning.requirement_parser import RequirementParseError  # noqa: E402

import negative_reg  # noqa: E402
import reg5_data  # noqa: E402
import resolution  # noqa: E402

INPUT_PATH = ROOT / "scripts" / "m3_1" / "cases" / "555_led_blinker_zh.txt"
OUT = HERE / "out" / "e2e"
WORK = OUT / "work"
PLAN_DIR = OUT / "plan"
LOG_DIR = HERE / "logs"
EDA_EXE = ROOT / "local" / "bin" / "lceda-pro.exe"
M3_2_PROJECT = ROOT / "local" / "eda" / "baseline"
M3_2_EPRJ3 = M3_2_PROJECT / "baseline.eprj3"
M3_2_ESCH2 = M3_2_PROJECT / "sch" / "Schematic2" / "P1.esch2"

LAYOUT: dict[str, dict[str, Any]] = {
    "U1": {"x": 600, "y": -400, "rotation": 0, "mirror": False},
    "R1": {"x": 720, "y": -330, "rotation": 0, "mirror": False},
    "R2": {"x": 730, "y": -420, "rotation": 0, "mirror": False},
    "R3": {"x": 450, "y": -400, "rotation": 180, "mirror": False},
    "C1": {"x": 480, "y": -560, "rotation": 180, "mirror": False},
    "C2": {"x": 790, "y": -450, "rotation": 180, "mirror": False},
    "LED1": {"x": 250, "y": -400, "rotation": 0, "mirror": False},
}


def _sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _hash_tree(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
            continue
        result[str(path.relative_to(root))] = sha256_file(path)
    return result


def history_hashes() -> dict[str, Any]:
    return {
        "scripts/m3_0": _hash_tree(ROOT / "scripts" / "m3_0"),
        "scripts/m3_1": _hash_tree(ROOT / "scripts" / "m3_1"),
        "scripts/m3_2": _hash_tree(ROOT / "scripts" / "m3_2"),
        "scripts/m3_3": _hash_tree(ROOT / "scripts" / "m3_3"),
        "m3_2_project": {
            name: sha256_file(path)
            for name, path in {"eprj3": M3_2_EPRJ3, "esch2": M3_2_ESCH2}.items()
            if path.exists()
        },
    }


def _git() -> dict[str, Any]:
    def run(*args: str) -> str:
        proc = subprocess.run(list(args), cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.stdout

    return {
        "head": run("git", "rev-parse", "--short", "HEAD").strip(),
        "status": run("git", "status", "--porcelain=v1").splitlines(),
        "diffStat": run("git", "diff", "--stat").splitlines(),
    }


def _environment() -> dict[str, Any]:
    version = "UNKNOWN"
    try:
        proc = subprocess.run([str(EDA_EXE), "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        version = lines[0] if lines else "UNKNOWN"
    except Exception:  # noqa: BLE001
        version = "UNKNOWN"
    return {
        "os": platform.platform(),
        "python": sys.version.replace("\n", " "),
        "edaExecutable": str(EDA_EXE),
        "edaVersion": version,
        "bridge": "scripts/m3_4/cli.py -> scripts/m3_0/cli.py",
        "bridgeVersionNote": "bridge version follows the JLCEDA Pro CLI header",
    }


def _build_specs(component_plan: dict[str, Any], catalog) -> list[ComponentSpec]:
    by_uuid = {d.device_uuid: d for d in catalog.devices}
    specs: list[ComponentSpec] = []
    for comp in component_plan["components"]:
        ref = comp["refdes"]
        if ref not in LAYOUT:
            raise UnsupportedError(f"no frozen layout for component {ref}", {"refdes": ref})
        dev = by_uuid.get(comp["library"]["device_uuid"])
        if dev is None:
            raise UnsupportedError("component is not present in the frozen EDA catalog", {"refdes": ref})
        specs.append(
            ComponentSpec.from_dict(
                {
                    "refdes": ref,
                    "library_uuid": comp["library"]["library_uuid"],
                    "library_name": dev.name,
                    "device_uuid": comp["library"]["device_uuid"],
                    "symbol_uuid": comp["library"]["symbol_uuid"],
                    "footprint_uuid": comp["library"]["footprint_uuid"],
                    "supplier_part": comp["supplier_part"],
                    "value": comp["parameters"].get("value") or comp["part_number"],
                    **LAYOUT[ref],
                }
            )
        )
    return specs


def _prompt(questions: list[str], text: str, answers: list[dict[str, Any]]) -> str | None:
    print("S1 NEEDS_INPUT，请补充以下参数：", file=sys.stderr)
    for q in questions:
        print(f"  - {q}", file=sys.stderr)
    try:
        answer = input("补充需求（直接输入，留空退出）: ").strip()
    except EOFError:
        answer = ""
    if not answer:
        return None
    answers.append({"questions": questions, "answer": answer})
    return text + " " + answer


def _close_quiet(cli: EdaCli, project) -> None:
    try:
        close(cli, project)
    except Exception:  # noqa: BLE001
        pass


def _decide_final(stages: dict[str, str]) -> str:
    for stage in ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"):
        value = stages.get(stage)
        if value in ("UNSUPPORTED", "EXECUTION_FAILED", "VALIDATION_FAILED"):
            return value
    if stages.get("S0") != "PASS" or stages.get("S1") != "PASS":
        return "NEEDS_INPUT"
    if stages.get("S2") == "UNKNOWN":
        return "NEEDS_INPUT"
    return "PASS" if all(stages.get(s) == "PASS" for s in ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9")) else "NEEDS_INPUT"


def run(args: argparse.Namespace, cli: EdaCli) -> dict[str, Any]:
    run_id = f"M3_4_Run_{int(time.time())}"
    mode = "interactive" if args.interactive else "batch"
    text = INPUT_PATH.read_text(encoding="utf-8")
    catalog = load_catalog()
    state: dict[str, Any] = {
        "runId": run_id,
        "mode": mode,
        "inputText": text,
        "inputPath": str(INPUT_PATH),
        "inputSha256": _sha_text(text),
        "stages": {},
        "blockingReasons": [],
        "interactiveAnswers": [],
        "catalogSha256": catalog.file_sha256,
    }
    project = None
    reopened = None
    try:
        # ---------------- S0 / S1 ----------------
        attempt = 0
        while True:
            attempt += 1
            try:
                result = generate_plan(text, catalog)
            except RequirementParseError as exc:
                state["stages"].update({"S0": "UNSUPPORTED"})
                state["blockingReasons"].append(f"requirement parse failed: {exc.reasons}")
                state["finalStatus"] = "UNSUPPORTED"
                state["error"] = str(exc)
                return state

            if result.requirement.open_questions:
                if args.interactive and attempt <= 3:
                    new_text = _prompt(result.requirement.open_questions, text, state["interactiveAnswers"])
                    if new_text:
                        text = new_text
                        state["inputText"] = text
                        state["inputSha256"] = _sha_text(text)
                        continue
                state["stages"]["S0"] = "NEEDS_INPUT"
                state["blockingReasons"] = list(result.requirement.open_questions)
                state["finalStatus"] = "NEEDS_INPUT"
                state["requirement"] = result.requirement.model_dump(mode="json")
                return state

            if result.netlist_plan is None or result.component_plan is None or result.report.verdict != "PASS":
                state["stages"]["S0"] = "PASS" if not result.requirement.open_questions else "NEEDS_INPUT"
                state["stages"]["S3"] = "VALIDATION_FAILED"
                state["blockingReasons"] = [c.check_id for c in result.report.checks if c.status == "FAIL"]
                state["finalStatus"] = "VALIDATION_FAILED"
                state["requirement"] = result.requirement.model_dump(mode="json")
                return state

            res = resolution.build(
                result.requirement, result.component_plan, catalog,
                mode=mode, interactive_answers=state["interactiveAnswers"],
            )
            if res["stages"]["S1"] != "PASS" and args.interactive and attempt <= 3:
                questions = [
                    r["parameter"] for r in res["records"]
                    if r["stage"] == "S1" and r["critical"] and r["verification"] != "PASS"
                ]
                new_text = _prompt(questions, text, state["interactiveAnswers"])
                if new_text:
                    text = new_text
                    state["inputText"] = text
                    state["inputSha256"] = _sha_text(text)
                    continue
            break

        requirement = result.requirement
        component_plan = result.component_plan.model_dump(mode="json")
        netlist_plan = result.netlist_plan.model_dump(mode="json")
        state["requirement"] = requirement.model_dump(mode="json")
        state["componentPlan"] = component_plan
        state["netlistPlan"] = netlist_plan
        state["planHashes"] = {
            "inputSha256": result.input_sha256,
            "catalogSha256": result.catalog_sha256,
            "planSha256": result.report.plan_sha256,
            "expectedNetlistSha256": result.report.expected_netlist_sha256,
        }
        state["planValidation"] = result.report.model_dump(mode="json")
        state["stages"]["S0"] = "PASS"
        state["stages"]["S3"] = "PASS" if result.report.verdict == "PASS" else "VALIDATION_FAILED"

        PLAN_DIR.mkdir(parents=True, exist_ok=True)
        artifact_hashes = write_artifacts(result, PLAN_DIR)
        (PLAN_DIR / "input.txt").write_text(text, encoding="utf-8", newline="\n")
        state["artifactHashes"] = artifact_hashes
        baseline_index = read_json(ROOT / "scripts" / "m3_1" / "out" / "run1" / "plan_index.json")
        baseline_artifacts = baseline_index.get("artifacts") or {}
        current_artifacts = {k: v for k, v in artifact_hashes.items() if k in baseline_artifacts}
        state["s0Replay"] = {
            "planSha256Match": baseline_index.get("plan_sha256") == result.report.plan_sha256,
            "expectedNetlistSha256Match": baseline_index.get("expected_netlist_sha256") == result.report.expected_netlist_sha256,
            "artifactHashesMatch": current_artifacts == baseline_artifacts,
            "baselineArtifacts": baseline_artifacts,
            "currentArtifacts": current_artifacts,
        }
        state["s0Replay"]["match"] = all(state["s0Replay"].values())

        # ---------------- S1 / S2 ----------------
        state["assumption"] = res
        state["stages"]["S1"] = res["stages"]["S1"]
        state["stages"]["S2"] = res["stages"]["S2"]
        state["parameterValidation"] = res["stages"]["S2"]
        write_json(OUT / "assumption_record.json", res)
        write_json(OUT / "parameter_validation.json", {
            "schema": "ParameterValidation.v1",
            "e1Override": "C1 effective-capacitance UNKNOWN does not block connectivity verification; overall terminal stays NEEDS_INPUT",
            "stages": res["stages"],
            "computed": res["computed"],
            "criticalUnknown": res["criticalUnknown"],
            "records": [r for r in res["records"] if r["stage"] == "S2"],
        })
        if res["stages"]["S1"] != "PASS":
            state["stages"]["S1"] = "NEEDS_INPUT"
            state["blockingReasons"] = res["criticalUnknown"] + res["criticalFailed"]
            state["finalStatus"] = "NEEDS_INPUT"
            return state
        if state["stages"]["S3"] != "PASS":
            state["finalStatus"] = "VALIDATION_FAILED"
            return state
        if not state["s0Replay"]["match"]:
            state["stages"]["S3"] = "VALIDATION_FAILED"
            state["blockingReasons"].append("S0 artifacts do not replay byte-for-byte against M3.1 run1")
            state["finalStatus"] = "VALIDATION_FAILED"
            return state

        specs = _build_specs(component_plan, catalog)
        state["componentSpecs"] = [s.to_js() for s in specs]
        if len(specs) != reg5_data.BASELINE["componentCount"]:
            state["stages"]["S2"] = "UNSUPPORTED"
            state["blockingReasons"].append(f"expected 7 selected components, got {len(specs)}")
            state["finalStatus"] = "UNSUPPORTED"
            return state

        # ---------------- S4 ----------------
        project = create_project(cli, run_id, workdir=WORK, log_prefix="040")
        project = ensure_schematic_page(cli, project, schematic_name=reg5_data.SCHEMATIC_NAME, workdir=WORK, log_prefix="041")
        state["project"] = project.to_dict()
        state["stages"]["S4"] = "PASS"

        # ---------------- S5 ----------------
        placement = place_all(cli, project, specs, workdir=WORK, log_prefix="050")
        pins = sum(len(c.get("pins") or []) for c in placement["components"])
        state["placement"] = {
            "schema": "PlacementResult.v1",
            "refdesOrder": placement["refdesOrder"],
            "componentCount": len(placement["components"]),
            "pinCount": pins,
            "components": placement["components"],
        }
        write_json(OUT / "e2e_placement.json", state["placement"])
        if len(placement["components"]) != 7 or pins != 20:
            raise ExecutionModuleError("placement did not produce 7 components / 20 pins", {"components": len(placement["components"]), "pins": pins})
        state["stages"]["S5"] = "PASS"

        # ---------------- S6 ----------------
        wire_plan = plan_wires(netlist_plan, placement["components"])
        write_json(OUT / "e2e_wire_plan.json", wire_plan)
        record = create_wires(cli, project, wire_plan, workdir=WORK, log_prefix="060")
        write_json(OUT / "e2e_wire_creation_record.json", record)
        save(cli, project, workdir=WORK, log_prefix="061")
        esch2 = project.eprj3.parent / "sch" / str(project.schematic_name) / f"{project.page_name}.esch2"
        if not esch2.exists():
            raise ExecutionModuleError("saved .esch2 not found", {"path": str(esch2)})
        state["wireCreation"] = {
            "plannedPaths": record["plannedPaths"],
            "plannedSegments": record["plannedSegments"],
            "actualWireGroups": record["actualWireGroups"],
            "nets": [{"net": n["net"], "paths": len(n["paths"]), "groupIds": sorted(set(n["groupIds"]))} for n in record["nets"]],
        }
        write_json(OUT / "e2e_wire_creation_summary.json", state["wireCreation"])
        state["stages"]["S6"] = "PASS"

        # ---------------- S7 L1–L4 ----------------
        net = validate_netlist(cli, project, netlist_plan, workdir=WORK, log_prefix="070")
        actual = net["actual"]
        comparison = net["comparison"]
        wires = actual["wires"]
        wire_stats = wire_summary(esch2, wires)
        geometry = verify_geometry(wire_plan, placement["components"], esch2, wires)
        crossings = enumerate_crossings(esch2, wires, {k: set(v) for k, v in actual["nets"].items()})
        write_json(OUT / "e2e_actual_netlist.json", actual)
        write_json(OUT / "e2e_expected_vs_actual.json", comparison)
        write_json(OUT / "e2e_wire_summary.json", wire_stats)
        write_json(OUT / "e2e_wire_geometry.json", geometry)
        write_json(OUT / "e2e_crossover.json", crossings)

        designators = [s.refdes for s in specs]
        primitive_ids = {ref: rec["primitiveId"] for ref, rec in placement["byRefdes"].items()}
        persist = validate_persistence(
            cli, project, designators, primitive_ids,
            workdir=WORK, esch2_path=esch2, log_prefix="075",
        )
        reopened = persist["project"]
        project = None
        net_after = validate_netlist(cli, reopened, netlist_plan, workdir=WORK, log_prefix="076")
        stats_after = wire_summary(esch2, net_after["actual"]["wires"])
        net_identical = (
            {k: set(v) for k, v in actual["nets"].items()}
            == {k: set(v) for k, v in net_after["actual"]["nets"].items()}
            and actual["pinToNet"] == net_after["actual"]["pinToNet"]
        )
        close(cli, reopened, log_prefix="077")
        reopened = None
        write_json(OUT / "e2e_l4_reopen.json", {
            "diff": persist["diff"],
            "hashesBefore": persist["hashesBefore"],
            "hashesAfter": persist["hashesAfter"],
            "netlistAfter": net_after["actual"],
            "netlistIdentical": net_identical,
            "lineCountBefore": wire_stats["lineRecordCount"],
            "lineCountAfter": stats_after["lineRecordCount"],
        })

        l1_ok = (
            len(actual["nets"]) == reg5_data.BASELINE["netCount"]
            and len(actual["pinToNet"]) == reg5_data.BASELINE["netPinCount"]
            and bool(actual.get("crossCheck", {}).get("jlc_vs_protel_identical"))
        )
        l2_ok = bool(comparison["pass"]) and all(v == 0 for v in comparison["summary"].values())
        l3_ok = (
            bool(wire_stats["ok"])
            and wire_stats["lineRecordCount"] == reg5_data.BASELINE["lineCount"]
            and wire_stats["lineGroupCount"] == reg5_data.BASELINE["wireGroupCount"]
            and wire_stats["diagonalCount"] == 0
            and bool(geometry["ok"])
            and crossings["verdict"] == "PASS"
            and len(crossings["endpointContacts"]) == 0
            and crossings["crossingCount"] == reg5_data.BASELINE["crossingCount"]
        )
        l4_ok = bool(persist["ok"]) and net_identical and stats_after["lineRecordCount"] == wire_stats["lineRecordCount"]
        state["verification"] = {
            "L1": {
                "status": "PASS" if l1_ok else "VALIDATION_FAILED",
                "readMethod": actual["readMethod"],
                "netCount": len(actual["nets"]),
                "pinCount": len(actual["pinToNet"]),
                "rawHashes": actual.get("rawHashes"),
                "crossCheck": actual.get("crossCheck"),
                "warnings": actual.get("warnings"),
            },
            "L2": {
                "status": "PASS" if l2_ok else "VALIDATION_FAILED",
                "expectedNetCount": comparison["expectedNetCount"],
                "actualNetCount": comparison["actualNetCount"],
                "summary": comparison["summary"],
            },
            "L3": {
                "status": "PASS" if l3_ok else "VALIDATION_FAILED",
                "crossingCount": crossings["crossingCount"],
                "verdict": crossings["verdict"],
                "endpointContacts": len(crossings["endpointContacts"]),
                "expectedCrossings": crossings["expectedCrossings"],
                "wireSummary": wire_stats,
                "geometry": {
                    "ok": geometry["ok"],
                    "nets": len(geometry.get("nets") or []),
                    "pinsOnWire": sum(1 for n in geometry.get("nets") or [] for p in n["pinChecks"] if p["on_actual_wire"]),
                    "pinTotal": sum(len(n["pinChecks"]) for n in geometry.get("nets") or []),
                },
            },
            "L4": {
                "status": "PASS" if l4_ok else "VALIDATION_FAILED",
                "identical": persist["diff"]["identical"],
                "componentsIdentical": persist["diff"]["componentsIdentical"],
                "wiresIdentical": persist["diff"]["wires"]["identical"],
                "netlistIdentical": net_identical,
                "lineCountBefore": wire_stats["lineRecordCount"],
                "lineCountAfter": stats_after["lineRecordCount"],
                "fileChanged": persist["diff"]["fileChanged"],
            },
        }
        state["stages"]["S7"] = "PASS" if (l1_ok and l2_ok and l3_ok and l4_ok) else "VALIDATION_FAILED"
        if state["stages"]["S7"] != "PASS":
            state["blockingReasons"].append("L1–L4 verification failed")
            state["finalStatus"] = "VALIDATION_FAILED"
            return state

        # ---------------- S8 negative ----------------
        project_path = Path(state["project"]["eprj3"])
        neg = negative_reg.run(
            cli, project_path,
            esch2, str(state["project"]["schematic_name"]), netlist_plan,
            PROJECT_ROOT / f"M3_4_Neg_{run_id}", log_prefix="080",
        )
        write_json(OUT / "negative_cases.json", neg)
        state["negative"] = neg
        state["stages"]["S8"] = "PASS" if neg["summary"]["pass"] else "VALIDATION_FAILED"
        if state["stages"]["S8"] != "PASS":
            state["blockingReasons"].append("negative tests did not detect all N1–N4")
            state["finalStatus"] = "VALIDATION_FAILED"
            return state

        # ---------------- S9 delivery ----------------
        delivery = {
            "eprj3": str(project_path),
            "esch2": str(esch2),
            "eprj3Bytes": project_path.stat().st_size,
            "esch2Bytes": esch2.stat().st_size,
            "hashes": {"eprj3": sha256_file(project_path), "esch2": sha256_file(esch2)},
            "reopenVerified": bool(l4_ok),
            "componentCount": len(placement["components"]),
            "pinCount": pins,
            "netCount": len(actual["nets"]),
            "lineCount": wire_stats["lineRecordCount"],
            "manualOpen": {
                "path": str(project_path),
                "schematic": state["project"].get("schematic_name"),
                "page": state["project"].get("page_name"),
            },
        }
        write_json(OUT / "delivery_check.json", delivery)
        state["delivery"] = delivery
        state["stages"]["S9"] = "PASS"

        state["finalStatus"] = _decide_final(state["stages"])
        state["parameterValidation"] = res["stages"]["S2"]
        state["electricalConnectivity"] = "PASS" if state["stages"]["S7"] == "PASS" else "FAIL"
        if state["finalStatus"] == "NEEDS_INPUT":
            state["blockingReasons"] = list(res["criticalUnknown"]) or ["critical parameter remains UNKNOWN"]
        return state
    except Exception:
        if reopened is not None:
            _close_quiet(cli, reopened)
        if project is not None:
            _close_quiet(cli, project)
        raise


def _manifest(state: dict[str, Any], args: argparse.Namespace, cli: EdaCli, started: datetime, ended: datetime,
              history_before: dict[str, Any], history_after: dict[str, Any], env: dict[str, Any], git: dict[str, Any]) -> dict[str, Any]:
    assumption_path = OUT / "assumption_record.json"
    negative_path = OUT / "negative_cases.json"
    delivery_path = OUT / "delivery_check.json"
    return {
        "schema": "RunManifest.v1",
        "run_id": state.get("runId"),
        "started_at": started.isoformat(),
        "ended_at": ended.isoformat(),
        "mode": state.get("mode"),
        "environment": env,
        "input": {
            "text": state.get("inputText"),
            "path": state.get("inputPath"),
            "sha256": state.get("inputSha256"),
            "chars": len(state.get("inputText") or ""),
        },
        "requirement": state.get("requirement"),
        "extraction": (state.get("requirement") or {}).get("extraction"),
        "assumptions": (state.get("requirement") or {}).get("assumptions"),
        "open_questions": (state.get("requirement") or {}).get("open_questions"),
        "parameterSources": {
            "assumption_record": str(assumption_path),
            "sha256": sha256_file(assumption_path) if assumption_path.exists() else None,
            "stages": (state.get("assumption") or {}).get("stages"),
            "criticalUnknown": (state.get("assumption") or {}).get("criticalUnknown"),
            "computed": (state.get("assumption") or {}).get("computed"),
        },
        "componentBinding": {
            "catalog": str(CATALOG_PATH),
            "catalogSha256": state.get("catalogSha256"),
            "componentPlanPath": str(PLAN_DIR / "components.json"),
            "specs": state.get("componentSpecs"),
        },
        "netlistPlan": {
            "path": str(PLAN_DIR / "netlist_plan.json"),
            "sha256": (state.get("planHashes") or {}).get("planSha256"),
            "expectedNetlistSha256": (state.get("planHashes") or {}).get("expectedNetlistSha256"),
            "data": state.get("netlistPlan"),
        },
        "s0Replay": state.get("s0Replay"),
        "project": state.get("project"),
        "actualNetlist": {
            "nets": (state.get("verification") or {}).get("L1"),
            "comparison": (state.get("verification") or {}).get("L2"),
            "crossover": (state.get("verification") or {}).get("L3"),
            "persistence": (state.get("verification") or {}).get("L4"),
        },
        "negative": {
            "path": str(negative_path),
            "summary": (state.get("negative") or {}).get("summary"),
            "cases": (state.get("negative") or {}).get("cases"),
        },
        "delivery": {
            "path": str(delivery_path),
            "data": state.get("delivery"),
        },
        "fileHashes": {
            "input": state.get("inputSha256"),
            "catalog": state.get("catalogSha256"),
            "planSha256": (state.get("planHashes") or {}).get("planSha256"),
            "expectedNetlistSha256": (state.get("planHashes") or {}).get("expectedNetlistSha256"),
            "artifacts": state.get("artifactHashes"),
            "project": (state.get("delivery") or {}).get("hashes"),
        },
        "historyHashes": {
            "before": history_before,
            "after": history_after,
            "unchanged": history_before == history_after,
        },
        "cliLogs": {
            "dir": str(LOG_DIR),
            "calls": [
                {"argv": r.argv, "exitCode": r.exit_code, "logName": r.log_name}
                for r in cli.records
            ],
        },
        "git": git,
        "stages": state.get("stages"),
        "terminal": {
            "status": state.get("finalStatus"),
            "electricalConnectivity": state.get("electricalConnectivity"),
            "parameterValidation": state.get("parameterValidation"),
            "blockingReasons": state.get("blockingReasons"),
        },
        "error": state.get("error"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M3.4 S0–S10 end-to-end runner")
    ap.add_argument("--interactive", action="store_true", help="在 S1 缺失参数时主动询问")
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    history_before = history_hashes()
    started = datetime.now(timezone.utc)
    cli = EdaCli(cli_path=HERE / "cli.py", cwd=ROOT, timeout=600.0)
    state: dict[str, Any]
    try:
        state = run(args, cli)
    except Exception as exc:  # noqa: BLE001
        state = {
            "runId": f"M3_4_Run_failed_{int(time.time())}",
            "mode": "interactive" if args.interactive else "batch",
            "stages": {},
            "finalStatus": getattr(exc, "terminal_state", "EXECUTION_FAILED"),
            "blockingReasons": [f"{type(exc).__name__}: {exc}"],
            "error": f"{type(exc).__name__}: {exc}",
            "details": getattr(exc, "details", None),
        }
    ended = datetime.now(timezone.utc)
    history_after = history_hashes()
    env = _environment()
    git = _git()
    state["historyUnchanged"] = history_before == history_after
    if not state["historyUnchanged"]:
        state["finalStatus"] = "FAILED_HISTORY_CHANGED"
        state.setdefault("blockingReasons", []).append("M3.0–M3.3 history hashes changed")

    manifest = _manifest(state, args, cli, started, ended, history_before, history_after, env, git)
    write_json(OUT / "run_manifest.json", manifest)
    summary = {
        "run_id": state.get("runId"),
        "status": state.get("finalStatus"),
        "electricalConnectivity": state.get("electricalConnectivity"),
        "parameterValidation": state.get("parameterValidation"),
        "stages": state.get("stages"),
        "blockingReasons": state.get("blockingReasons"),
        "historyUnchanged": state["historyUnchanged"],
        "project": (state.get("project") or {}).get("eprj3"),
        "evidence": str(OUT / "run_manifest.json"),
    }
    write_json(OUT / "run_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if state.get("finalStatus") == "PASS":
        return 0
    if state.get("finalStatus") == "NEEDS_INPUT":
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
