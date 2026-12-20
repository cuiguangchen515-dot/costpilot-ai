"""M4.4.3 电气验证专项测试（离线）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "backend", ROOT / "scripts" / "m4_4_3"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_verification as rv  # noqa: E402
from app.execution import compare, expected_from_plan  # noqa: E402

BASE_RUN = Path(__file__).parent / "fixtures" / "m4_4_2"
rv.BASE_RUN = Path(__file__).parent / "fixtures" / "m4_4_2"
FINAL_RUN = Path(__file__).parent / "fixtures" / "m4_4_3"


def _case(case_id: str) -> dict:
    return rv._load_case(case_id)


def test_base_netlist_matches_plan_and_wire_attribution() -> None:
    for case_id in rv.CASES:
        data = _case(case_id)
        wire_plan = json.loads((BASE_RUN / "cases" / case_id / "wire_plan.json").read_text(encoding="utf-8"))
        check = rv._base_check(case_id, data, wire_plan)
        assert check["ok"], (case_id, check)
        assert check["netsEqual"] and check["pinToNetEqual"] and check["wireAttributionOk"]
        assert check["persistenceIdentical"]


def test_compare_detects_all_offline_anomalies() -> None:
    data = _case("m4_4_1_rc_lowpass")
    expected = expected_from_plan(data["plan"]["netlist_plan"])
    results = rv._comparison_cases(data["actual"], expected, data["actual"]["pinToNet"])
    assert {r["id"]: r["pass"] for r in results} == {
        "UNKNOWN_PIN": True,
        "EXTRA_NET": True,
        "MISSING_NET": True,
        "NAME_MISMATCH": True,
    }


def test_missing_net_compare_reports_missing_and_open() -> None:
    data = _case("m4_4_1_rc_lowpass")
    expected = expected_from_plan(data["plan"]["netlist_plan"])
    nets = {k: set(v) for k, v in data["actual"]["nets"].items()}
    pins = dict(data["actual"]["pinToNet"])
    name = next(n for n in nets if len(nets[n]) >= 2)
    for pin in nets.pop(name):
        pins[pin] = None
    summary = compare(expected, nets, pins)["summary"]
    assert summary["MISSING_NET"] > 0
    assert summary["OPEN"] > 0


def test_short_bridge_is_orthogonal_and_clear_of_pins() -> None:
    for case_id in rv.CASES:
        data = _case(case_id)
        placement = json.loads((BASE_RUN / "cases" / case_id / "placement.json").read_text(encoding="utf-8"))
        path, net_a, net_b = rv._bridge_path(data["actual"], placement["components"])
        assert net_a != net_b
        assert len(path) >= 2
        for a, b in zip(path, path[1:]):
            assert a != b
            assert a[0] == b[0] or a[1] == b[1]


def test_target_nets_have_at_least_two_pins_and_differ() -> None:
    for case_id in rv.CASES:
        data = _case(case_id)
        open_net, float_net = rv._targets(data["actual"])
        assert open_net != float_net
        assert len(data["actual"]["nets"][open_net]) >= 2
        assert len(data["actual"]["nets"][float_net]) >= 1


def test_final_run_summary_and_originals() -> None:
    summary = json.loads((FINAL_RUN / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "PASS"
    assert summary["negativeCases"] == {"total": 9, "passed": 9, "failed": []}
    assert summary["baseChecks"] == {"total": 3, "passed": 3}
    assert all(summary["compareCases"].values())
    assert summary["originalsUnchanged"] is True
    originals = json.loads((FINAL_RUN / "originals.json").read_text(encoding="utf-8"))
    assert originals["before"] == originals["after"]
