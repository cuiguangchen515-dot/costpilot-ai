"""PCB 自动布线、铺铜、布线后 DRC、Gerber/钻孔生成测试。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.manufacturing import (
    autoroute_layout,
    build_layout,
    run_full_drc,
    run_routing_drc,
    validate_fabrication,
    write_pcb_exports,
)


def _component(refdes: str, symbol: str, footprint: str, value: str, supplier: str, pins: int = 2) -> dict:
    return {
        "module_id": refdes,
        "refdes": refdes,
        "role": "capacitor" if refdes.startswith("C") else "resistor",
        "device_key": symbol,
        "device_uuid": f"dev-{refdes}",
        "symbol_uuid": f"sym-{refdes}",
        "footprint_uuid": f"fp-{refdes}",
        "symbol_name": symbol,
        "footprint_name": footprint,
        "value": value,
        "supplier_part": supplier,
        "pins": [{"port_id": f"P{i}", "pin": str(i), "pin_name": str(i)} for i in range(1, pins + 1)],
        "placement": {"x": 450.0, "y": -420.0, "rotation": 0, "mirror": False},
    }


def _rc_plan() -> dict:
    components = [
        _component("C1", "GRM188R72A103KA01D", "C0603", "10nF", "C6261804"),
        _component("R1", "RMC06038.2K1%N", "R0603", "8.2k", "C325628"),
    ]
    nets = [
        {"name": "GND", "net_class": "ground", "pins": [{"pin": "C1.2"}]},
        {"name": "VIN", "net_class": "signal", "pins": [{"pin": "R1.1"}]},
        {"name": "VOUT", "net_class": "signal", "pins": [{"pin": "C1.1"}, {"pin": "R1.2"}]},
    ]
    return {
        "binding": {
            "status": "BOUND",
            "plan": {
                "components": components,
                "netlist_plan": {"components": [c["refdes"] for c in components], "nets": nets},
                "external_nets": ["VIN", "VOUT", "GND"],
                "no_connect": [],
            },
        }
    }


def _unsupported_plan() -> dict:
    components = [
        _component("C1", "GRM188R72A103KA01D", "C0603", "10nF", "C6261804"),
        _component("R1", "RMC06038.2K1%N", "R0603", "8.2k", "C325628"),
        _component("U1", "NE555", "DIP-8", "NE555", "", 8),
    ]
    nets = [
        {"name": "VOUT", "net_class": "signal", "pins": [{"pin": "C1.1"}, {"pin": "R1.2"}, {"pin": "U1.1"}]},
        {"name": "GND", "net_class": "ground", "pins": [{"pin": "C1.2"}, {"pin": "U1.8"}]},
    ]
    return {
        "binding": {
            "status": "BOUND",
            "plan": {
                "components": components,
                "netlist_plan": {"components": [c["refdes"] for c in components], "nets": nets},
                "external_nets": ["VOUT", "GND"],
                "no_connect": [],
            },
        }
    }


def _routed():
    return autoroute_layout(build_layout(_rc_plan()))


def test_autoroute_generates_trace_via_and_ground_plane():
    layout = _routed()
    assert layout["routing_status"] == "ROUTED"
    assert layout["routing"]["mode"] == "CLOUD_AUTOROUTER_INTERMEDIATE_NOT_JLCEDA"
    assert layout["routing"]["scope"] == "RC_LOWPASS_2PIN_2LAYER_MANHATTAN"
    vout = next(trace for trace in layout["routing"]["traces"] if trace["net"] == "VOUT")
    assert len(vout["points"]) >= 4
    assert vout["layer"] == "TOP"
    assert len(layout["routing"]["vias"]) == 1
    assert layout["routing"]["vias"][0]["net"] == "GND"
    assert layout["routing"]["pour"]["net"] == "GND"
    assert layout["routing"]["pour"]["layer"] == "BOTTOM"
    assert layout["routing"]["stats"]["segment_count"] >= 5


def test_post_route_drc_clean_for_rc():
    drc = run_full_drc(_routed())
    assert drc["status"] == "PASS"
    assert drc["scope"] == "POST_ROUTE_COMPOSITE"
    assert drc["summary"]["connectivity"] == {"nets_checked": 1, "connected": 1, "failed": 0}
    assert drc["summary"]["clearance_violations"] == 0
    assert drc["summary"]["unrouted_nets"] == 0
    assert drc["summary"]["shorts"] == 0
    assert drc["summary"]["vias"] == 1
    checks = {check["check_id"]: check for check in drc["checks"]}
    assert checks["CONNECTIVITY"]["status"] == "PASS"
    assert checks["CLEARANCE"]["status"] == "PASS"
    assert checks["UNROUTED"]["status"] == "PASS"
    assert checks["SHORT"]["status"] == "PASS"


def test_autoroute_rejects_unsupported_topology_without_fake_traces():
    layout = autoroute_layout(build_layout(_unsupported_plan()))
    assert layout["routing_status"] == "UNSUPPORTED_TOPOLOGY"
    assert layout["routing"]["traces"] == []
    assert layout["routing"]["vias"] == []
    assert layout["routing"]["pour"] is None
    drc = run_full_drc(layout)
    assert drc["status"] == "FAIL"
    checks = {check["check_id"]: check for check in drc["checks"]}
    assert checks["UNROUTED"]["status"] == "FAIL"


def test_post_route_drc_detects_short_between_different_nets():
    layout = _routed()
    layout["routing"]["traces"].append(
        {
            "id": "TX",
            "net": "VIN",
            "layer": "TOP",
            "width_mm": 0.5,
            "points": [[4.0, 6.5], [15.0, 6.5]],
        }
    )
    drc = run_routing_drc(layout)
    checks = {check["check_id"]: check for check in drc["checks"]}
    assert checks["SHORT"]["status"] == "FAIL"
    assert drc["summary"]["shorts"] >= 1


def test_post_route_drc_detects_clearance_violation():
    layout = _routed()
    # 与 VOUT 水平段平行且小于 0.3mm 间距，但不接触。
    layout["routing"]["traces"].append(
        {
            "id": "TX",
            "net": "VIN",
            "layer": "TOP",
            "width_mm": 0.5,
            "points": [[4.0, 7.2], [15.0, 7.2]],
        }
    )
    drc = run_routing_drc(layout)
    checks = {check["check_id"]: check for check in drc["checks"]}
    assert checks["SHORT"]["status"] == "PASS"
    assert checks["CLEARANCE"]["status"] == "FAIL"
    assert drc["summary"]["clearance_violations"] >= 1


def test_post_route_drc_detects_unrouted_and_disconnected():
    layout = _routed()
    layout["routing"]["traces"] = [
        trace for trace in layout["routing"]["traces"] if trace["net"] != "VOUT"
    ]
    drc = run_routing_drc(layout)
    checks = {check["check_id"]: check for check in drc["checks"]}
    assert checks["CONNECTIVITY"]["status"] == "FAIL"
    assert checks["UNROUTED"]["status"] == "FAIL"
    assert drc["summary"]["unrouted_nets"] == 1


def test_gerber_and_drill_generated_and_validated(tmp_path: Path):
    result = write_pcb_exports(tmp_path, _rc_plan())
    manifest = result["fabrication"]["manifest"]
    assert manifest["status"] == "PASS"
    assert manifest["gerber"]["status"] == "PASS"
    assert manifest["drill"]["status"] == "PASS"
    assert manifest["gerber"]["external_gerbv"]["status"] == "PASS"
    assert manifest["drill"]["external_gerbv"]["status"] == "PASS"
    assert len(manifest["gerber"]["files"]) == 5
    assert manifest["drill"]["counts"] == {"holes": 1, "tools": 1}
    assert validate_fabrication(tmp_path)["status"] == "PASS"

    for item in manifest["gerber"]["files"]:
        text = (tmp_path / "exports" / item["file"]).read_text(encoding="utf-8")
        assert text.startswith("G04 #@! TF.GenerationSoftware,")
        assert "%FSLAX46Y46*%" in text and "%MOMM*%" in text
        assert "M02*" in text
    bottom = (tmp_path / "exports" / "gerber" / "bottom_copper.gbr").read_text(encoding="utf-8")
    assert "G36*" in bottom and "G37*" in bottom
    drill = (tmp_path / "exports" / "drill" / "plated_holes.drl").read_text(encoding="utf-8")
    assert drill.startswith("M48") and drill.rstrip().endswith("M30")
    assert len(re.findall(r"^X[0-9.]+Y[0-9.]+$", drill, re.M)) == 1


def test_gerber_validator_rejects_out_of_bounds_coordinate(tmp_path: Path):
    result = write_pcb_exports(tmp_path, _rc_plan())
    path = tmp_path / "exports" / "gerber" / "top_copper.gbr"
    text = path.read_text(encoding="utf-8").replace("X6600000Y5400000D02*", "X999999999Y5400000D02*", 1)
    path.write_text(text, encoding="utf-8")
    assert validate_fabrication(tmp_path)["status"] == "FAIL"


def test_fabrication_zip_contains_layers_drill_and_manifest(tmp_path: Path):
    result = write_pcb_exports(tmp_path, _rc_plan())
    import zipfile

    with zipfile.ZipFile(result["fabrication"]["zip_path"]) as archive:
        names = set(archive.namelist())
    assert {
        "gerber/top_copper.gbr",
        "gerber/bottom_copper.gbr",
        "gerber/board_outline.gbr",
        "gerber/top_soldermask.gbr",
        "gerber/bottom_soldermask.gbr",
        "drill/plated_holes.drl",
        "fabrication_manifest.json",
    } <= names
    manifest = json.loads((tmp_path / "exports" / "fabrication_manifest.json").read_text(encoding="utf-8"))
    assert manifest["mode"] == "CLOUD_INTERMEDIATE_NOT_JLCEDA"
    assert manifest["limitations"]
