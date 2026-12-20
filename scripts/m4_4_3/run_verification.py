"""M4.4.3 电气验证：负向用例与网表/导线一致性。

基于 M4.4.2 的三个真实工程副本构造：
  SHORT（跨网桥接）、OPEN（删除多导线网络的一段）、FLOATING（删除整个网络导线）；
并离线验证 UNKNOWN_PIN / EXTRA_NET / MISSING_NET / NAME_MISMATCH。

原工程只读；每个负向用例单独复制、单独打开、单独关闭。
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.execution import (  # noqa: E402
    EdaCli,
    build_actual,
    compare,
    expected_from_plan,
    render_template,
    sha256_file,
    write_json,
)

OUT_ROOT = Path(__file__).resolve().parent / "out"
TEMPLATE = Path(__file__).resolve().parent / "neg_construct.js"
BASE_RUN = ROOT / "scripts" / "m4_4_2" / "out" / "M4_4_2_Run_20261206_231906"
CASES = [
    "m4_4_1_555_blinker",
    "m4_4_1_rc_lowpass",
    "m4_4_1_opamp_non_inverting",
]
FROZEN = [
    "docs/eda_m3_4_e2e_report.md",
    "docs/eda_m4_1_acceptance_report.md",
    "docs/m4_1_1/acceptance_summary.md",
    "scripts/m3_4/out/e2e/run_manifest.json",
]


def _load_case(case_id: str) -> dict[str, Any]:
    case_dir = BASE_RUN / "cases" / case_id
    result = json.loads((case_dir / "result.json").read_text(encoding="utf-8"))
    plan = json.loads((case_dir / "schematic_plan.json").read_text(encoding="utf-8"))
    actual = json.loads((case_dir / "actual_netlist.json").read_text(encoding="utf-8"))
    persistence = json.loads((case_dir / "persistence.json").read_text(encoding="utf-8"))
    return {"result": result, "plan": plan, "actual": actual, "persistence": persistence}


def _base_check(case_id: str, data: dict[str, Any], wire_plan: dict[str, Any]) -> dict[str, Any]:
    plan = data["plan"]
    actual = data["actual"]
    expected = {n["name"]: {p["pin"] for p in n["pins"]} for n in plan["netlist_plan"]["nets"]}
    actual_nets = {k: set(v) for k, v in actual["nets"].items()}
    expected_pin_net = {pin: net for net, pins in expected.items() for pin in pins}
    wire_nets = sorted({w["net"] for w in actual["wires"]})
    wire_ok = all(w in expected for w in wire_nets) and all(
        any(w["net"] == net for w in actual["wires"]) for net in expected
    )
    persistence = data["persistence"]
    return {
        "case_id": case_id,
        "netsEqual": actual_nets == expected,
        "pinToNetEqual": actual["pinToNet"] == expected_pin_net,
        "wireAttributionOk": wire_ok,
        "wireNets": wire_nets,
        "wireCount": len(actual["wires"]),
        "plannedPaths": wire_plan["precheck"]["counts"]["paths"],
        "persistenceIdentical": bool(persistence.get("diff", {}).get("identical")),
        "fileChanged": persistence.get("diff", {}).get("fileChanged"),
        "ok": (
            actual_nets == expected
            and actual["pinToNet"] == expected_pin_net
            and wire_ok
            and bool(persistence.get("diff", {}).get("identical"))
        ),
    }


def _bridge_path(actual: dict[str, Any], components: list[dict[str, Any]]) -> tuple[list[list[float]], str, str]:
    """从两个不同网络的导线拐点出发，经器件下方绕行短接，避开器件本体与引脚。"""
    pin_points: list[tuple[float, float]] = []
    for comp in components:
        for pin in comp.get("pins") or []:
            pin_points.append((float(pin["x"]), float(pin["y"])))
    pin_set = set(pin_points)
    wire_ys = [
        float(wire["line"][i + 1])
        for wire in actual["wires"]
        for i in range(0, len(wire.get("line") or []) - 1, 2)
    ]
    detour_y = round(min([y for _, y in pin_points] + wire_ys) - 80.0, 3)

    def clear(segment: list[list[float]]) -> bool:
        (ax, ay), (bx, by) = segment
        for px, py in pin_points:
            if ax == bx:
                if abs(px - ax) <= 12.0 and min(ay, by) - 12.0 <= py <= max(ay, by) + 12.0:
                    return False
            else:
                if abs(py - ay) <= 12.0 and min(ax, bx) - 12.0 <= px <= max(ax, bx) + 12.0:
                    return False
        return True

    points_by_net: dict[str, list[tuple[float, float]]] = {}
    for wire in actual["wires"]:
        line = wire.get("line") or []
        net = wire.get("net")
        if not net:
            continue
        bucket = points_by_net.setdefault(net, [])
        for index in range(0, len(line) - 1, 2):
            point = (float(line[index]), float(line[index + 1]))
            if point in pin_set or point in bucket:
                continue
            bucket.append(point)

    nets = sorted(points_by_net)
    for i, na in enumerate(nets):
        for nb in nets[i + 1:]:
            for ax, ay in points_by_net[na][:40]:
                for bx, by in points_by_net[nb][:40]:
                    if (ax, ay) == (bx, by):
                        continue
                    if ax == bx:
                        path = [[ax, ay], [ax, detour_y], [bx, by]]
                    else:
                        path = [[ax, ay], [ax, detour_y], [bx, detour_y], [bx, by]]
                    segments = [[path[k], path[k + 1]] for k in range(len(path) - 1)]
                    if all(a != b for a, b in segments) and all(clear(seg) for seg in segments):
                        return path, na, nb
    raise RuntimeError("no clearance-safe bridge route for SHORT")


def _targets(actual: dict[str, Any]) -> tuple[str, str]:
    by_net: dict[str, int] = {}
    pins: dict[str, int] = {}
    for wire in actual["wires"]:
        by_net[wire["net"]] = by_net.get(wire["net"], 0) + 1
    for net, members in actual["nets"].items():
        pins[net] = len(members)
    eligible = [n for n, count in pins.items() if count >= 2]
    open_net = max(eligible or list(by_net), key=lambda n: (by_net.get(n, 0), pins.get(n, 0)))
    candidates = [n for n, count in pins.items() if count == 2 and n != open_net]
    float_net = candidates[0] if candidates else next(n for n in pins if n != open_net)
    return open_net, float_net


def _project_hashes(eprj3: Path, esch2: Path) -> dict[str, str]:
    return {name: sha256_file(p) for name, p in {"eprj3": eprj3, "esch2": esch2}.items() if p.exists()}


def _run_mutation(
    cli: EdaCli,
    case_id: str,
    mutation: str,
    base_eprj3: Path,
    schematic: str,
    netlist_plan: dict[str, Any],
    work_root: Path,
    log_dir: Path,
    payload: dict[str, Any],
) -> dict[str, Any]:
    ts = time.strftime("%Y%m%d_%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"
    dest = work_root / f"{case_id}_{mutation}_{ts}"
    entry: dict[str, Any] = {
        "case_id": case_id,
        "mutation": mutation,
        "construction": payload,
        "expectedCodes": payload["expectedCodes"],
        "detectedCodes": [],
        "pass": False,
    }
    session = None
    try:
        shutil.copytree(base_eprj3.parent, dest)
        copy_eprj3 = dest / base_eprj3.name
        entry["copyPath"] = str(copy_eprj3)
        js = render_template(
            TEMPLATE,
            work_root / f"neg_{case_id}_{mutation}.js",
            {
                "__SCHEMATIC__": schematic,
                "__MODE__": payload["mode"],
                "__CASE_ID__": f"{case_id}_{mutation}",
                "__TARGET_NET__": payload.get("targetNet") or "",
                "__BRIDGE_PATH__": json.dumps(payload.get("bridgePath") or []),
            },
        )
        session = cli.open(copy_eprj3, log_name=f"{case_id}_{mutation}_open")
        probe = cli.invoke(session, js, log_name=f"{case_id}_{mutation}_invoke")
        entry["probeOk"] = bool(probe.get("ok"))
        entry["operation"] = probe.get("operation")
        actual = build_actual(probe)
        expected = expected_from_plan(netlist_plan)
        comparison = compare(expected, {k: set(v) for k, v in actual["nets"].items()}, actual["pinToNet"])
        entry["detectedCodes"] = [code for code, count in comparison["summary"].items() if count]
        entry["detected"] = {code: comparison["summary"].get(code, 0) for code in payload["expectedCodes"]}
        entry["compareSummary"] = comparison["summary"]
        entry["actualNets"] = actual["nets"]
        entry["pass"] = bool(probe.get("ok")) and all(
            comparison["summary"].get(code, 0) > 0 for code in payload["expectedCodes"]
        )
        entry["saveOk"] = bool((probe.get("save") or {}).get("ok")) if isinstance(probe.get("save"), dict) else None
    except Exception as exc:  # noqa: BLE001
        entry["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if session is not None:
            try:
                cli.close(session, log_name=f"{case_id}_{mutation}_close")
            except Exception:  # noqa: BLE001
                pass
    write_json(log_dir.parent / "negatives" / f"{case_id}__{mutation}.json", entry)
    return entry


def _comparison_cases(actual: dict[str, Any], expected: dict[str, set[str]], pin_to_net: dict[str, str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    base_pins = dict(pin_to_net)

    # UNKNOWN_PIN：实际网表出现计划外引脚。
    nets = {k: set(v) for k, v in actual["nets"].items()}
    pins = dict(base_pins)
    nets.setdefault("GND", set()).add("U9.99")
    pins["U9.99"] = "GND"
    summary = compare(expected, nets, pins)["summary"]
    results.append({"id": "UNKNOWN_PIN", "detected": summary["UNKNOWN_PIN"], "pass": summary["UNKNOWN_PIN"] > 0})

    # EXTRA_NET：实际网表出现计划外网络。
    nets = {k: set(v) for k, v in actual["nets"].items()}
    pins = dict(base_pins)
    nets["N_EXTRA"] = {"U9.98"}
    pins["U9.98"] = "N_EXTRA"
    summary = compare(expected, nets, pins)["summary"]
    results.append({"id": "EXTRA_NET", "detected": summary["EXTRA_NET"], "pass": summary["EXTRA_NET"] > 0})

    # MISSING_NET：实际网表缺失一个计划网络。
    nets = {k: set(v) for k, v in actual["nets"].items()}
    pins = dict(base_pins)
    missing = next(n for n in nets if len(nets[n]) >= 2)
    for pin in nets.pop(missing):
        pins[pin] = None
    summary = compare(expected, nets, pins)["summary"]
    results.append({"id": "MISSING_NET", "detected": summary["MISSING_NET"], "pass": summary["MISSING_NET"] > 0})

    # NAME_MISMATCH：引脚集合一致但网络名不同。
    nets = {k: set(v) for k, v in actual["nets"].items()}
    pins = dict(base_pins)
    old = next(iter(nets))
    new_name = "RENAMED_" + old
    nets[new_name] = nets.pop(old)
    for pin, net in list(pins.items()):
        if net == old:
            pins[pin] = new_name
    summary = compare(expected, nets, pins)["summary"]
    results.append({"id": "NAME_MISMATCH", "detected": summary["NAME_MISMATCH"], "pass": summary["NAME_MISMATCH"] > 0})
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M4.4.3 electrical verification negatives")
    ap.add_argument("--timeout", type=float, default=600.0)
    args = ap.parse_args(argv)
    started = datetime.now(timezone.utc)
    run_id = "M4_4_3_Run_" + started.astimezone().strftime("%Y%m%d_%H%M%S")
    out_dir = OUT_ROOT / run_id
    work_root = out_dir / "copies"
    logs = out_dir / "logs"
    for p in (out_dir, work_root, logs, out_dir / "negatives"):
        p.mkdir(parents=True, exist_ok=True)
    import os

    os.environ["M4_1_1_LOG_DIR"] = str(logs)

    cli = EdaCli(cli_path=ROOT / "scripts" / "m4_1_1" / "cli.py", cwd=ROOT, timeout=args.timeout)
    base_checks: list[dict[str, Any]] = []
    negatives: list[dict[str, Any]] = []
    originals_before: dict[str, dict[str, str]] = {}
    originals_after: dict[str, dict[str, str]] = {}

    for case_id in CASES:
        data = _load_case(case_id)
        base_eprj3 = Path(data["result"]["project"]["eprj3"])
        esch2 = Path(data["result"]["esch2"])
        schematic = data["result"]["project"]["schematic_name"]
        originals_before[case_id] = _project_hashes(base_eprj3, esch2)
        wire_plan = json.loads((BASE_RUN / "cases" / case_id / "wire_plan.json").read_text(encoding="utf-8"))
        check = _base_check(case_id, data, wire_plan)
        base_checks.append(check)
        if not check["ok"]:
            continue

        actual = data["actual"]
        placement = json.loads((BASE_RUN / "cases" / case_id / "placement.json").read_text(encoding="utf-8"))
        bridge, net_a, net_b = _bridge_path(actual, placement["components"])
        open_net, float_net = _targets(actual)
        plan = data["plan"]["netlist_plan"]

        negatives.append(_run_mutation(
            cli, case_id, "SHORT", base_eprj3, schematic, plan, work_root, logs,
            {"mode": "bridge", "bridgePath": bridge, "netA": net_a, "netB": net_b, "expectedCodes": ["SHORT"]},
        ))
        negatives.append(_run_mutation(
            cli, case_id, "OPEN", base_eprj3, schematic, plan, work_root, logs,
            {"mode": "delete_wire", "targetNet": open_net, "expectedCodes": ["OPEN"]},
        ))
        negatives.append(_run_mutation(
            cli, case_id, "FLOATING", base_eprj3, schematic, plan, work_root, logs,
            {"mode": "delete_all_net", "targetNet": float_net, "expectedCodes": ["FLOATING"]},
        ))
        originals_after[case_id] = _project_hashes(base_eprj3, esch2)

    first = _load_case(CASES[0])
    expected = expected_from_plan(first["plan"]["netlist_plan"])
    compare_cases = _comparison_cases(
        first["actual"], expected, first["actual"]["pinToNet"]
    )
    write_json(out_dir / "base_check.json", base_checks)
    write_json(out_dir / "compare_cases.json", compare_cases)
    write_json(out_dir / "originals.json", {"before": originals_before, "after": originals_after})

    originals_unchanged = originals_before == originals_after
    all_base = all(c["ok"] for c in base_checks) and len(base_checks) == len(CASES)
    all_neg = all(n.get("pass") for n in negatives) and len(negatives) == len(CASES) * 3
    all_compare = all(c["pass"] for c in compare_cases)
    status = "PASS" if all_base and all_neg and all_compare and originals_unchanged else "FAILED"
    summary = {
        "schema": "M4_4_3_Summary.v1",
        "run_id": run_id,
        "status": status,
        "baseChecks": {"total": len(base_checks), "passed": sum(1 for c in base_checks if c["ok"])},
        "negativeCases": {
            "total": len(negatives),
            "passed": sum(1 for n in negatives if n.get("pass")),
            "failed": [f"{n['case_id']}:{n['mutation']}" for n in negatives if not n.get("pass")],
        },
        "compareCases": {c["id"]: c["pass"] for c in compare_cases},
        "originalsUnchanged": originals_unchanged,
    }
    write_json(out_dir / "summary.json", summary)
    artifacts = {}
    for path in sorted(out_dir.rglob("*.json")):
        if "__pycache__" in path.parts:
            continue
        artifacts[str(path.relative_to(out_dir)).replace("\\", "/")] = sha256_file(path)
    manifest = {
        "run_id": run_id,
        "command": "python scripts/m4_4_3/run_verification.py",
        "environment": {"platform": platform.platform(), "python": platform.python_version()},
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "out_dir": str(out_dir).replace("\\", "/"),
        "frozen_hashes": {p: sha256_file(ROOT / p) for p in FROZEN},
        "artifacts": artifacts,
        "cliCalls": [{"argv": r.argv, "exitCode": r.exit_code, "logName": r.log_name} for r in cli.records],
        "summary": summary,
    }
    write_json(out_dir / "run_manifest.json", manifest)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
