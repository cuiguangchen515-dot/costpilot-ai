"""M4.4.4 局部修改专项测试（离线 + 最终真实运行证据）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "backend", ROOT / "scripts" / "m4_4_4"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_modification as rv  # noqa: E402
from app.execution.modification import move_pin_net, replace_component  # noqa: E402
from app.schematic.models import SchematicPlan  # noqa: E402

rv.BASE_RUN = Path(__file__).parent / "fixtures" / "m4_4_2"
FINAL_RUN = Path(__file__).parent / "fixtures" / "m4_4_4"


def _plan(case: str) -> SchematicPlan:
    return SchematicPlan(**rv._base(case)["plan"])


def test_replace_rc_keeps_netlist_changes_bom() -> None:
    plan = _plan("m4_4_1_rc_lowpass")
    modified, change = replace_component(
        plan, "R1", "R_68K", new_value="68k", change_id="t", title="t"
    )
    old = next(c for c in plan.components if c.refdes == "R1")
    new = next(c for c in modified.components if c.refdes == "R1")
    assert old.device_uuid != new.device_uuid
    assert new.device_uuid == "e8000dce1bc2400bac62fc70285942f1"
    assert (old.value, new.value) == ("10k", "68k")
    assert modified.netlist_plan.expected_netlist_sha256 == plan.netlist_plan.expected_netlist_sha256
    assert change.affected_nets == ["VIN", "VOUT"]
    assert change.components_preserved == 1
    assert not change.requires_rewire


def test_change_parameter_c1_15n_to_10n() -> None:
    plan = _plan("m4_4_1_rc_lowpass")
    modified, change = replace_component(
        plan, "C1", "C_10N", new_value="10nF", change_id="t", title="t"
    )
    new = next(c for c in modified.components if c.refdes == "C1")
    assert new.value == "10nF"
    assert new.device_uuid == "ba0ef844dedf4abe96b23ed2bec15b20"
    assert change.affected_nets == ["GND", "VOUT"]
    assert modified.netlist_plan.expected_netlist_sha256 == plan.netlist_plan.expected_netlist_sha256


def test_swap_module_ne555dr_requires_local_rewire() -> None:
    plan = _plan("m4_4_1_555_blinker")
    modified, change = replace_component(
        plan, "U1", "NE555DR", new_value="NE555DR", change_id="t", title="t",
        requires_rewire=True, new_device=rv.NE555DR,
    )
    u1 = next(c for c in modified.components if c.refdes == "U1")
    assert u1.device_uuid == "d2b9b9aa50994a128219dcbb4e3e5bd8"
    assert u1.symbol_uuid == "396035e2943a4a708b9e6c54ebc78363"
    assert u1.value == "NE555DR"
    assert change.affected_nets == ["5V", "GND", "N_CTRL", "N_DIS", "N_OUT", "N_TRIG"]
    assert change.requires_rewire
    assert modified.netlist_plan.expected_netlist_sha256 == plan.netlist_plan.expected_netlist_sha256


def test_move_pin_net_c2_1_to_gnd() -> None:
    plan = _plan("m4_4_1_555_blinker")
    modified, change = move_pin_net(plan, "C2", "1", "GND", change_id="t", title="t")
    nets = {n.name: {p.pin for p in n.pins} for n in modified.netlist_plan.nets}
    assert nets["N_CTRL"] == {"U1.5"}
    assert "C2.1" in nets["GND"]
    assert "C2.1" not in nets["N_CTRL"]
    assert change.affected_nets == ["GND", "N_CTRL"]
    assert change.requires_rewire
    assert modified.netlist_plan.expected_netlist_sha256 != plan.netlist_plan.expected_netlist_sha256


def test_invalid_replacement_is_rejected() -> None:
    plan = _plan("m4_4_1_rc_lowpass")
    with pytest.raises(ValueError):
        replace_component(plan, "R1", "NE555", change_id="t", title="t")


def test_final_run_all_four_pass_and_originals_unchanged() -> None:
    summary = json.loads((FINAL_RUN / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "PASS"
    assert summary["passed"] == summary["total"] == 4
    assert summary["originalsUnchanged"] is True
    for detail in summary["details"]:
        assert detail["status"] == "PASS", detail
        assert all(v == 0 for v in detail["netlistSummary"].values())
        assert detail["persistence"]["identical"] is True
        assert detail["persistence"]["netlistAfterReopenPass"] is True
    originals = json.loads((FINAL_RUN / "originals.json").read_text(encoding="utf-8"))
    assert originals["before"] == originals["after"]
