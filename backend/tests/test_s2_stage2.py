"""Stage2 minimal regression: LDO GND/VOUT contract, 3D binding gate, EBOM.
Offline only.  A PASS here is NOT a native EDA/DRC/3D acceptance result.
"""
import copy
import zipfile
import pytest

from app.design.quality.ldo_netmap import (
    all_pins, compile_ldo_contract, net_plan, pad_geometry, power_traces,
    validate_trace_geometry, verify_3d_bindings,
)
from app.design.quality.net_contract import ContractError, compare_closed_loop
from app.manufacturing.ldo import build_jlc_epro2, validate_ldo_epro2


def test_ldo_contract_has_complete_gnd_and_vout():
    c = compile_ldo_contract()
    assert len(c["pin_to_net"]) == 11
    assert c["nets"]["GND"] == ["C1.2", "C2.2", "J1.2", "J2.2", "U1.1"]
    assert c["nets"]["VOUT"] == ["C2.1", "J2.1", "U1.2"]
    assert c["nets"]["VIN"] == ["C1.1", "J1.1", "U1.3"]


@pytest.mark.parametrize("missing", ["U1.1", "C1.2", "C2.2", "C2.1", "U1.2"])
def test_missing_gnd_or_vout_pin_is_rejected(missing):
    plan = copy.deepcopy(net_plan())
    for net in plan["nets"]:
        net["pins"] = [p for p in net["pins"] if p != missing]
    from app.design.quality.net_contract import compile_contract
    with pytest.raises(ContractError, match="unassigned"):
        compile_contract(plan, all_pins())


def test_duplicate_pin_is_rejected():
    plan = copy.deepcopy(net_plan())
    plan["nets"][0]["pins"].append("U1.1")
    from app.design.quality.net_contract import compile_contract
    with pytest.raises(ContractError, match="unknown or repeated"):
        compile_contract(plan, all_pins())


def test_pad_geometry_matches_declared_placement():
    pads = pad_geometry()
    assert (pads["C1.1"]["x"], pads["C1.1"]["y"]) == (14.73, 20.0)
    assert (pads["U1.1"]["x"], pads["U1.1"]["y"]) == (22.0, 15.5)
    assert (pads["U1.2"]["x"], pads["U1.2"]["y"]) == (24.0, 17.5)
    assert (pads["U1.3"]["x"], pads["U1.3"]["y"]) == (22.0, 19.5)
    assert (pads["C2.1"]["x"], pads["C2.1"]["y"]) == (34.73, 20.0)


def test_power_traces_connect_same_net_and_avoid_foreign_pads():
    result = validate_trace_geometry()
    assert result["status"] == "PASS", result["issues"]
    assert all(t["net"] != "GND" for t in power_traces())


def test_foreign_pad_short_is_detected():
    traces = power_traces() + [{"net": "VIN", "start": [34.0, 20.0], "end": [35.5, 20.0]}]
    result = validate_trace_geometry(traces)
    assert result["status"] == "FAIL"
    assert any("foreign pad C2.1" in issue for issue in result["issues"])


def test_cross_net_trace_crossing_is_detected():
    traces = power_traces() + [{"net": "VIN", "start": [24.0, 19.0], "end": [24.0, 25.0]}]
    result = validate_trace_geometry(traces)
    assert result["status"] == "FAIL"
    assert any("cross" in issue for issue in result["issues"])


def test_3d_binding_gate_blocks_without_native_query():
    assert verify_3d_bindings([], {"U1": "C6186"})["status"] == "BLOCKED"
    bad = [{"refdes": "U1", "supplierPart": "C6186", "modelUuid": "TODO", "source": "native_library_query", "evidence_ref": "x"}]
    assert verify_3d_bindings(bad, {"U1": "C6186"})["status"] == "FAIL"
    fake_source = [{"refdes": "U1", "supplierPart": "C6186", "modelUuid": "a" * 32, "source": "guess", "evidence_ref": "x"}]
    assert verify_3d_bindings(fake_source, {"U1": "C6186"})["status"] == "FAIL"
    good = [{"refdes": "U1", "supplierPart": "C6186", "modelUuid": "a" * 32, "source": "native_library_query", "evidence_ref": "native.json"}]
    assert verify_3d_bindings(good, {"U1": "C6186"})["status"] == "PASS"
    assert verify_3d_bindings(good, {"U1": "C9999"})["status"] == "FAIL"


def test_generated_epro2_has_no_fake_poured_and_conditional_status(tmp_path):
    out = tmp_path / "ldo.epro2"
    build_jlc_epro2(2, out)
    result = validate_ldo_epro2(out, 2)
    assert result["errors"] == []
    assert result["status"] == "CONDITIONAL"
    assert result["pour"]["status"] == "BLOCKED"
    assert result["three_d"]["status"] == "BLOCKED"
    inner = zipfile.ZipFile(out)
    text = inner.read([n for n in inner.namelist() if n.endswith(".epru")][0]).decode()
    assert '"type": "POURED"' not in text
    assert '"netName": "VOUT"' in text


def test_save_reopen_netlist_difference_is_fail():
    c = compile_ldo_contract()
    pins = [{"pin": p, "net": n} for p, n in c["pin_to_net"].items()]
    snap = {"pins": pins, "nc_markers": [], "evidence_ref": "native/sch.json"}
    assert compare_closed_loop(c, snap, snap, snap, snap)["status"] == "PASS"
    reopened = copy.deepcopy(snap)
    next(p for p in reopened["pins"] if p["pin"] == "C2.1")["net"] = None
    assert compare_closed_loop(c, snap, snap, reopened, snap)["status"] == "FAIL"
