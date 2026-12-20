"""M4.4.4 局部修改与修改后复验。

四个场景（均在工程副本上执行，不重建整工程）：
1. RC 工程替换 R1 10k → 68k；
2. RC 工程替换 C1 15nF → 10nF（改参数）；
3. 555 工程替换 U1 NE555 → NE555DR（换模块，需局部重布 6 个网络）；
4. 555 工程把 C2.1 从 N_CTRL 改接到 GND（改网络连接）。

每个场景都生成 ChangePlan、影响范围，并重新执行网表比较与保存重开验证。
"""
from __future__ import annotations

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
    close,
    compare,
    expected_from_plan,
    render_template,
    sha256_file,
    validate_netlist,
    validate_persistence,
    write_json,
)
from app.execution.generic_router import plan_generic  # noqa: E402
from app.execution.modification import move_pin_net, replace_component  # noqa: E402
from app.schematic.models import PadInfo, PinInfo, RealDevice  # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
TEMPLATE = Path(__file__).resolve().parent / "modify.js"
BASE_RUN = ROOT / "scripts" / "m4_4_2" / "out" / "M4_4_2_Run_20261206_231906"
FROZEN = [
    "docs/eda_m3_4_e2e_report.md",
    "docs/eda_m4_1_acceptance_report.md",
    "docs/m4_1_1/acceptance_summary.md",
    "scripts/m3_4/out/e2e/run_manifest.json",
]

NE555DR = RealDevice(
    key="NE555DR",
    role="timer_555",
    device_uuid="d2b9b9aa50994a128219dcbb4e3e5bd8",
    library_uuid="0819f05c4eef4c71ace90d822a990e87",
    symbol_uuid="396035e2943a4a708b9e6c54ebc78363",
    footprint_uuid="9dc8c3c77596437188be634a9fd884fc",
    symbol_name="NE555DR_C695838",
    footprint_name="SOP-8_L5.0-W4.0-P1.27-LS6.0-BL",
    value="NE555DR",
    manufacturer_part="NE555DR",
    supplier_part="C695838",
    pins=[
        PinInfo(number="1", name="GND"),
        PinInfo(number="2", name="TRIG"),
        PinInfo(number="3", name="OUT"),
        PinInfo(number="4", name="RESET"),
        PinInfo(number="5", name="CONT"),
        PinInfo(number="6", name="THRES"),
        PinInfo(number="7", name="DISCH"),
        PinInfo(number="8", name="VCC"),
    ],
    pads=[PadInfo(number=str(i)) for i in range(1, 9)],
    source="LIVE_EDA",
    evidence=["scripts/m4_4_4/out/probe/ne555dr_details.json#device"],
)
DEVICE_NAMES = {"NE555DR": "NE555DR"}


def _base(case_id: str) -> dict[str, Any]:
    case_dir = BASE_RUN / "cases" / case_id
    return {
        "result": json.loads((case_dir / "result.json").read_text(encoding="utf-8")),
        "plan": json.loads((case_dir / "schematic_plan.json").read_text(encoding="utf-8")),
        "placement": json.loads((case_dir / "placement.json").read_text(encoding="utf-8")),
        "actual": json.loads((case_dir / "actual_netlist.json").read_text(encoding="utf-8")),
    }


def _plan_from_dict(plan_dict: dict[str, Any]):
    from app.schematic.models import SchematicPlan

    return SchematicPlan(**plan_dict)


def _copy(base_eprj3: Path, tag: str, work_root: Path) -> Path:
    dest = work_root / f"{tag}_{datetime.now().strftime('%H%M%S')}_{int(time.time() * 1000) % 1000:03d}"
    shutil.copytree(base_eprj3.parent, dest)
    return dest / base_eprj3.name


def _invoke(cli: EdaCli, session: str, project, schematic: str, mode: str, params: dict[str, Any], log_name: str) -> dict[str, Any]:
    js = render_template(
        TEMPLATE,
        OUT_ROOT / "work" / f"mod_{log_name}.js",
        {
            "__SCHEMATIC__": schematic,
            "__MODE__": mode,
            "__PARAMS_JSON__": json.dumps(params, ensure_ascii=False),
        },
    )
    return cli.invoke(session, js, log_name=log_name, timeout=420000)


def _components_from_snapshot(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    comps: list[dict[str, Any]] = []
    for comp in snapshot.get("components") or []:
        pins = comp.get("pins") or []
        if not comp.get("designator") or not pins:
            continue
        comps.append(
            {
                "refdes": comp["designator"],
                "detail": {"x": comp.get("x"), "y": comp.get("y")},
                "pins": [
                    {"pinNumber": str(p["pinNumber"]), "x": p.get("x"), "y": p.get("y")}
                    for p in pins
                ],
            }
        )
    return comps


def _component_refdes_map(snapshot: dict[str, Any]) -> dict[str, str]:
    return {c["designator"]: c["primitiveId"] for c in snapshot.get("components") or [] if c.get("designator") and c.get("pins")}


def _validate(cli: EdaCli, project, plan_dict: dict[str, Any], log_prefix: str) -> tuple[dict[str, Any], dict[str, Any]]:
    net = validate_netlist(cli, project, plan_dict["netlist_plan"], workdir=project.eprj3.parent, log_prefix=log_prefix)
    return net, net["comparison"]


def _persist(
    cli: EdaCli, project, esch2: Path, snapshot: dict[str, Any], plan_dict: dict[str, Any], log_prefix: str
) -> dict[str, Any]:
    designators = sorted(c["refdes"] for c in plan_dict["components"])
    ids = _component_refdes_map(snapshot)
    persist = validate_persistence(cli, project, designators, ids, workdir=project.eprj3.parent, esch2_path=esch2, log_prefix=log_prefix)
    reopened = persist["project"]
    try:
        net_after = validate_netlist(cli, reopened, plan_dict["netlist_plan"], workdir=reopened.eprj3.parent, log_prefix=log_prefix + "_reopen")
        identical = net_after["comparison"]["pass"]
    finally:
        close(cli, reopened, log_prefix=log_prefix + "_reopen")
    return {
        "ok": bool(persist["ok"]) and identical,
        "identical": bool(persist["diff"]["identical"]),
        "componentsIdentical": bool(persist["diff"]["componentsIdentical"]),
        "wiresIdentical": bool(persist["diff"]["wires"]["identical"]),
        "fileChanged": persist["diff"]["fileChanged"],
        "netlistAfterReopenPass": identical,
        "diff": persist["diff"],
    }


def _run_replace(
    cli: EdaCli,
    scenario: dict[str, Any],
    work_root: Path,
    out_dir: Path,
) -> dict[str, Any]:
    base = scenario["base"]
    plan_dict = base["plan"]
    plan = _plan_from_dict(plan_dict)
    new_device = scenario.get("new_device")
    modified, change = replace_component(
        plan,
        scenario["refdes"],
        scenario["new_device_key"],
        new_value=scenario.get("new_value"),
        change_id=scenario["change_id"],
        title=scenario["title"],
        requires_rewire=bool(scenario.get("requires_rewire")),
        new_device=new_device,
    )
    case_dir = out_dir / "cases" / scenario["change_id"]
    case_dir.mkdir(parents=True, exist_ok=True)
    write_json(case_dir / "change_plan.json", change.model_dump(mode="json"))
    write_json(case_dir / "modified_plan.json", modified.model_dump(mode="json"))

    base_eprj3 = Path(base["result"]["project"]["eprj3"])
    copy_path = _copy(base_eprj3, scenario["change_id"], work_root)
    result: dict[str, Any] = {"change_id": scenario["change_id"], "case_id": base["plan"]["case_id"], "status": "FAILED"}
    session = None
    try:
        session = cli.open(copy_path, log_name="m444_" + scenario["change_id"])
        project = _ProjectView(session, copy_path, base["result"]["project"], "")
        esch2 = copy_path.parent / "sch" / project.schematic_name / f"{project.page_name}.esch2"
        params = {
            "refdes": scenario["refdes"],
            "deviceUuid": modified.components[[c.refdes for c in modified.components].index(scenario["refdes"])].device_uuid,
            "libraryUuid": modified.components[[c.refdes for c in modified.components].index(scenario["refdes"])].library_uuid,
            "deviceName": DEVICE_NAMES.get(scenario["new_device_key"], scenario.get("device_name") or new_device.symbol_name if new_device else None),
            "value": modified.components[[c.refdes for c in modified.components].index(scenario["refdes"])].value,
            "projectId": project.project_id,
            "schematicName": project.schematic_name,
            "pageName": project.page_name,
        }
        if params["deviceName"] is None:
            from app.schematic.devices import DEVICES

            params["deviceName"] = DEVICES[scenario["new_device_key"]].symbol_name
        probe = _invoke(cli, session, project, project.schematic_name, "replace", params, scenario["change_id"] + "_replace")
        write_json(case_dir / "modify_probe.json", {"ok": probe.get("ok"), "operation": probe.get("operation"), "error": probe.get("error")})
        if not probe.get("ok"):
            raise RuntimeError(f"replace failed: {probe.get('error')}")
        snapshot = probe["after"]
        components = _components_from_snapshot(snapshot)
        write_json(case_dir / "placement_after.json", components)

        modified_netlist = modified.netlist_plan.model_dump(mode="json")
        net = validate_netlist(cli, project, modified_netlist, workdir=case_dir, log_prefix=scenario["change_id"] + "_net1")
        if not net["comparison"]["pass"]:
            wire_plan = plan_generic(modified_netlist, components)
            routes = [r for r in wire_plan["routes"] if r["net"] in change.affected_nets]
            rewire = _invoke(
                cli, session, project, project.schematic_name, "rewire",
                {"nets": change.affected_nets, "routes": routes},
                scenario["change_id"] + "_rewire",
            )
            write_json(case_dir / "rewire_probe.json", {"ok": rewire.get("ok"), "operation": rewire.get("operation"), "error": rewire.get("error")})
            if not rewire.get("ok"):
                raise RuntimeError(f"rewire failed: {rewire.get('error')}")
            snapshot = rewire["after"]
            components = _components_from_snapshot(snapshot)
            net = validate_netlist(cli, project, modified_netlist, workdir=case_dir, log_prefix=scenario["change_id"] + "_net2")
        write_json(case_dir / "expected_vs_actual.json", net["comparison"])
        if not net["comparison"]["pass"]:
            raise RuntimeError(f"netlist mismatch: {net['comparison']['summary']}")
        result["rewired"] = "rewire_probe.json" in [p.name for p in case_dir.iterdir()]
        persist = _persist(cli, project, esch2, snapshot, modified.model_dump(mode="json"), scenario["change_id"] + "_persist")
        write_json(case_dir / "persistence.json", persist["diff"])
        if not persist["ok"]:
            raise RuntimeError("persistence mismatch")
        result.update(
            {
                "status": "PASS",
                "changePlan": change.model_dump(mode="json"),
                "netlistSummary": net["comparison"]["summary"],
                "persistence": {k: v for k, v in persist.items() if k != "diff"},
                "copyPath": str(copy_path),
            }
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if session is not None:
            try:
                cli.close(session, log_name="m444_" + scenario["change_id"] + "_close")
            except Exception:  # noqa: BLE001
                pass
    write_json(case_dir / "result.json", result)
    return result


class _ProjectView:
    def __init__(self, session_id: str, eprj3: Path, project_dict: dict[str, Any], esch2: str):
        self.session_id = session_id
        self.eprj3 = eprj3
        self.project_id = project_dict["project_id"]
        self.schematic_name = project_dict["schematic_name"]
        self.page_name = project_dict["page_name"]
        self.esch2 = Path(esch2)


def _gnd_target(snapshot: dict[str, Any], pin_points: set[tuple[float, float]]) -> tuple[float, float]:
    candidates: list[tuple[float, float]] = []
    for wire in snapshot.get("wires") or []:
        if wire.get("net") != "GND":
            continue
        line = wire.get("line") or []
        for i in range(0, len(line) - 1, 2):
            point = (float(line[i]), float(line[i + 1]))
            if point not in pin_points:
                candidates.append(point)
    if not candidates:
        raise RuntimeError("no GND wire vertex for connector")
    return candidates[0]


def _run_move_net(cli: EdaCli, scenario: dict[str, Any], work_root: Path, out_dir: Path) -> dict[str, Any]:
    base = scenario["base"]
    plan = _plan_from_dict(base["plan"])
    modified, change = move_pin_net(
        plan, scenario["refdes"], scenario["pin"], scenario["to_net"],
        change_id=scenario["change_id"], title=scenario["title"],
    )
    case_dir = out_dir / "cases" / scenario["change_id"]
    case_dir.mkdir(parents=True, exist_ok=True)
    write_json(case_dir / "change_plan.json", change.model_dump(mode="json"))
    write_json(case_dir / "modified_plan.json", modified.model_dump(mode="json"))

    base_eprj3 = Path(base["result"]["project"]["eprj3"])
    copy_path = _copy(base_eprj3, scenario["change_id"], work_root)
    result: dict[str, Any] = {"change_id": scenario["change_id"], "case_id": base["plan"]["case_id"], "status": "FAILED"}
    session = None
    try:
        session = cli.open(copy_path, log_name="m444_" + scenario["change_id"])
        project = _ProjectView(session, copy_path, base["result"]["project"], "")
        esch2 = copy_path.parent / "sch" / project.schematic_name / f"{project.page_name}.esch2"
        snap_probe = _invoke(
            cli, session, project, project.schematic_name, "snapshot", {},
            scenario["change_id"] + "_snapshot",
        )
        if not snap_probe.get("ok"):
            raise RuntimeError("snapshot failed")
        snapshot = snap_probe["before"]
        components = _components_from_snapshot(snapshot)
        write_json(case_dir / "placement_before.json", components)
        pin_points = {(float(p["x"]), float(p["y"])) for c in components for p in c["pins"]}
        pins = {f"{c['refdes']}.{p['pinNumber']}": (float(p["x"]), float(p["y"])) for c in components for p in c["pins"]}
        centers = {c["refdes"]: (float(c["detail"]["x"]), float(c["detail"]["y"])) for c in components}
        target_pin = f"{scenario['refdes']}.{scenario['pin']}"
        ux, uy = pins[target_pin]
        source_pin = f"{scenario['source_stub_refdes']}.{scenario['source_stub_pin']}"
        sx, sy = pins[source_pin]
        scx, scy = centers[scenario["source_stub_refdes"]]
        stub_dir = 1 if sx >= scx else -1
        source_stub = [[sx, sy], [sx + stub_dir * 80.0, sy]]
        gx, gy = _gnd_target(snapshot, pin_points)
        all_ys = [p[1] for p in pin_points] + [
            float(w["line"][i + 1]) for w in snapshot.get("wires") or [] for i in range(0, len(w.get("line") or []) - 1, 2)
        ]
        detour_y = round(min(all_ys) - 80.0, 3)
        connector = [[ux, uy], [ux, detour_y], [gx, detour_y], [gx, gy]]
        _invoke(
            cli, session, project, project.schematic_name, "move_net",
            {
                "fromNet": scenario["from_net"],
                "toNet": scenario["to_net"],
                "stubPath": source_stub,
                "connectorPath": connector,
            },
            scenario["change_id"] + "_move",
        )
        after_probe = _invoke(
            cli, session, project, project.schematic_name, "snapshot", {},
            scenario["change_id"] + "_after",
        )
        snapshot_after = after_probe["before"]
        modified_netlist = modified.netlist_plan.model_dump(mode="json")
        net = validate_netlist(cli, project, modified_netlist, workdir=case_dir, log_prefix=scenario["change_id"] + "_net")
        write_json(case_dir / "expected_vs_actual.json", net["comparison"])
        if not net["comparison"]["pass"]:
            raise RuntimeError(f"netlist mismatch: {net['comparison']['summary']}")
        persist = _persist(cli, project, esch2, snapshot_after, modified.model_dump(mode="json"), scenario["change_id"] + "_persist")
        write_json(case_dir / "persistence.json", persist["diff"])
        if not persist["ok"]:
            raise RuntimeError("persistence mismatch")
        result.update(
            {
                "status": "PASS",
                "changePlan": change.model_dump(mode="json"),
                "stubPath": source_stub,
                "connectorPath": connector,
                "netlistSummary": net["comparison"]["summary"],
                "persistence": {k: v for k, v in persist.items() if k != "diff"},
                "copyPath": str(copy_path),
            }
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if session is not None:
            try:
                cli.close(session, log_name="m444_" + scenario["change_id"] + "_close")
            except Exception:  # noqa: BLE001
                pass
    write_json(case_dir / "result.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    from app.execution import EdaCli as _EdaCli

    started = datetime.now(timezone.utc)
    run_id = "M4_4_4_Run_" + started.astimezone().strftime("%Y%m%d_%H%M%S")
    out_dir = OUT_ROOT / run_id
    work_root = out_dir / "copies"
    logs = out_dir / "logs"
    for p in (out_dir, work_root, logs):
        p.mkdir(parents=True, exist_ok=True)
    import os

    os.environ["M4_1_1_LOG_DIR"] = str(logs)
    cli = _EdaCli(cli_path=ROOT / "scripts" / "m4_1_1" / "cli.py", cwd=ROOT, timeout=600.0)

    rc = _base("m4_4_1_rc_lowpass")
    t555 = _base("m4_4_1_555_blinker")
    scenarios = [
        {
            "change_id": "m444_replace_rc",
            "title": "RC 工程 R1 10kΩ → 68kΩ（真实器件替换）",
            "base": rc,
            "refdes": "R1",
            "new_device_key": "R_68K",
            "new_value": "68k",
        },
        {
            "change_id": "m444_change_parameter",
            "title": "RC 工程 C1 15nF → 10nF（参数变更）",
            "base": rc,
            "refdes": "C1",
            "new_device_key": "C_10N",
            "new_value": "10nF",
        },
        {
            "change_id": "m444_swap_module",
            "title": "555 工程 U1 NE555 → NE555DR（模块替换，局部重布）",
            "base": t555,
            "refdes": "U1",
            "new_device_key": "NE555DR",
            "new_value": "NE555DR",
            "new_device": NE555DR,
            "requires_rewire": True,
            "device_name": "NE555DR",
        },
        {
            "change_id": "m444_change_net",
            "title": "555 工程 C2.1 从 N_CTRL 改接 GND（网络连接变更）",
            "base": t555,
            "refdes": "C2",
            "pin": "1",
            "from_net": "N_CTRL",
            "to_net": "GND",
            "source_stub_refdes": "U1",
            "source_stub_pin": "5",
        },
    ]

    originals_before = {
        "555": {"eprj3": sha256_file(Path(t555["result"]["project"]["eprj3"])), "esch2": sha256_file(Path(t555["result"]["esch2"]))},
        "rc": {"eprj3": sha256_file(Path(rc["result"]["project"]["eprj3"])), "esch2": sha256_file(Path(rc["result"]["esch2"]))},
    }
    results: list[dict[str, Any]] = []
    for scenario in scenarios:
        if scenario.get("pin"):
            res = _run_move_net(cli, scenario, work_root, out_dir)
        else:
            res = _run_replace(cli, scenario, work_root, out_dir)
        results.append(res)
        print(json.dumps({"change": res["change_id"], "status": res["status"], "error": res.get("error")}, ensure_ascii=False))

    originals_after = {
        "555": {"eprj3": sha256_file(Path(t555["result"]["project"]["eprj3"])), "esch2": sha256_file(Path(t555["result"]["esch2"]))},
        "rc": {"eprj3": sha256_file(Path(rc["result"]["project"]["eprj3"])), "esch2": sha256_file(Path(rc["result"]["esch2"]))},
    }
    originals_unchanged = originals_before == originals_after
    passed = sum(1 for r in results if r.get("status") == "PASS")
    summary = {
        "schema": "M4_4_4_Summary.v1",
        "run_id": run_id,
        "status": "PASS" if passed == len(scenarios) and originals_unchanged else "FAILED",
        "changes": {r["change_id"]: r.get("status") for r in results},
        "passed": passed,
        "total": len(scenarios),
        "originalsUnchanged": originals_unchanged,
        "details": [
            {
                "change_id": r["change_id"],
                "status": r.get("status"),
                "rewired": r.get("rewired"),
                "netlistSummary": r.get("netlistSummary"),
                "persistence": r.get("persistence"),
                "error": r.get("error"),
            }
            for r in results
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(out_dir / "originals.json", {"before": originals_before, "after": originals_after})
    artifacts = {
        str(p.relative_to(out_dir)).replace("\\", "/"): sha256_file(p)
        for p in sorted(out_dir.rglob("*.json"))
        if "copies" not in p.parts
    }
    manifest = {
        "run_id": run_id,
        "command": "python scripts/m4_4_4/run_modification.py",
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
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
