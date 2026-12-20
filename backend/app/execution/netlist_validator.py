"""netlist_validator：读取 EDA 实际网表并做逐网络逐引脚比较与交点判定。

纪律（E1 / M3.3 结论）：
  - 实际网表只能由本模块调用 ``sch_Netlist.getNetlist`` 读取，绝不接受调用者传入的“实际值”；
  - ``sch_SourceNetlist.getNetlistInRegion`` 不可用时记录 UNSUPPORTED，不伪造；
  - JLCEDA 与 Protel2 两种格式交叉核对；
  - 比较的是每个网络的完整引脚集合，不是网络数量；
  - 关键 UNKNOWN 不得判 PASS。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .cli import (
    TEMPLATES,
    ExecutionModuleError,
    InvalidInputError,
    UnsupportedError,
    render_template,
)
from .project_manager import ProjectRef
from .schematic_router import is_orthogonal, parse_esch_lines

TOL = 0.25

EXPECTED_CROSSINGS_M3_2: list[dict[str, Any]] = [
    {"id": "C1", "nets": ["N_OUT", "N_TRIG"], "point": [500.0, -400.0]},
    {"id": "C2", "nets": ["5V", "N_DIS"], "point": [670.0, -390.0]},
    {"id": "C3", "nets": ["5V", "N_CTRL"], "point": [670.0, -410.0]},
    {"id": "C4", "nets": ["5V", "N_TRIG"], "point": [670.0, -400.0]},
    {"id": "C5", "nets": ["N_DIS", "N_CTRL"], "point": [710.0, -410.0]},
    {"id": "C6", "nets": ["N_CTRL", "N_TRIG"], "point": [680.0, -410.0]},
]


def parse_jlc(raw: str) -> dict[str, Any]:
    data = json.loads(raw)
    comps = data.get("components") or {}
    pin_to_net: dict[str, str | None] = {}
    designators: dict[str, str] = {}
    warnings: list[str] = []
    for uid, comp in comps.items():
        props = (comp or {}).get("props") or {}
        designator = props.get("Designator")
        if not designator:
            warnings.append(f"component {uid} has no Designator")
            continue
        designators[uid] = designator
        for num, info in ((comp or {}).get("pinInfoMap") or {}).items():
            number = str((info or {}).get("number", num))
            net = ((info or {}).get("net") or "").strip() or None
            pin = f"{designator}.{number}"
            if pin in pin_to_net and pin_to_net[pin] != net:
                warnings.append(f"pin {pin} appears twice with different nets {pin_to_net[pin]!r} / {net!r}")
            pin_to_net[pin] = net
    nets: dict[str, list[str]] = {}
    for pin, net in sorted(pin_to_net.items()):
        if net:
            nets.setdefault(net, []).append(pin)
    return {
        "format": "JLCEDA",
        "pinToNet": pin_to_net,
        "nets": {name: sorted(pins) for name, pins in nets.items()},
        "designators": designators,
        "warnings": warnings,
    }


def parse_protel(raw: str) -> dict[str, Any]:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    nets: dict[str, set[str]] = {}
    current: str | None = None
    in_net_block = False
    warnings: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped == "(":
            in_net_block = True
            current = None
            continue
        if stripped == ")":
            in_net_block = False
            current = None
            continue
        if not in_net_block or not stripped:
            continue
        if current is None:
            current = stripped
            nets.setdefault(current, set())
            continue
        token = stripped.split()[0]
        if "-" not in token:
            warnings.append(f"unrecognized pin entry in net {current}: {stripped!r}")
            continue
        designator, pin_number = token.rsplit("-", 1)
        nets[current].add(f"{designator}.{pin_number}")
    pin_to_net: dict[str, str] = {}
    for name, pins in nets.items():
        for pin in pins:
            pin_to_net[pin] = name
    return {
        "format": "Protel2",
        "pinToNet": pin_to_net,
        "nets": {name: sorted(pins) for name, pins in nets.items()},
        "warnings": warnings,
    }


def build_actual(probe: dict[str, Any]) -> dict[str, Any]:
    jlc_raw = ((probe.get("jlc") or {}).get("raw")) or ""
    protel_raw = ((probe.get("protel") or {}).get("raw")) or ""
    warnings: list[str] = []
    jlc = parse_jlc(jlc_raw) if jlc_raw else {"pinToNet": {}, "nets": {}, "warnings": ["missing JLCEDA netlist"]}
    protel = parse_protel(protel_raw) if protel_raw else {"pinToNet": {}, "nets": {}, "warnings": ["missing Protel2 netlist"]}
    warnings.extend(jlc.get("warnings") or [])
    warnings.extend(protel.get("warnings") or [])

    jlc_nets = {k: set(v) for k, v in (jlc.get("nets") or {}).items()}
    protel_nets = {k: set(v) for k, v in (protel.get("nets") or {}).items()}
    cross_check_ok = jlc_nets == protel_nets
    if not cross_check_ok:
        warnings.append("JLCEDA and Protel2 netlists disagree")
    for name in sorted(set(jlc_nets) | set(protel_nets)):
        if jlc_nets.get(name) != protel_nets.get(name):
            warnings.append(
                f"net {name}: JLCEDA={sorted(jlc_nets.get(name) or [])} Protel2={sorted(protel_nets.get(name) or [])}"
            )

    read_method = "sch_Netlist.getNetlist:JLCEDA (+Protel2 cross-check)"
    nets = {k: sorted(v) for k, v in jlc_nets.items()}
    if not nets and protel_nets:
        nets = {k: sorted(v) for k, v in protel_nets.items()}
        read_method = "sch_Netlist.getNetlist:Protel2 (JLCEDA unavailable)"
        warnings.append("using Protel2 netlist because JLCEDA returned no connectivity")
    pin_to_net = {pin: net for net, pins in nets.items() for pin in pins}
    return {
        "schema": "ActualNetlist.v1",
        "readMethod": read_method,
        "sourceApi": {
            "sch_SourceNetlist.getNetlistInRegion": "UNSUPPORTED: SYS_ApiError 尚未实现",
            "sch_Netlist.getNetlist": "OK" if (jlc_raw or protel_raw) else "FAILED",
        },
        "schematic": (probe.get("resolved") or {}).get("schematic"),
        "page": (probe.get("resolved") or {}).get("page"),
        "nets": nets,
        "pinToNet": pin_to_net,
        "wireCount": len(probe.get("wires") or []),
        "wires": probe.get("wires") or [],
        "rawHashes": {
            "jlc": hashlib.sha256(jlc_raw.encode("utf-8")).hexdigest() if jlc_raw else None,
            "protel": hashlib.sha256(protel_raw.encode("utf-8")).hexdigest() if protel_raw else None,
        },
        "crossCheck": {"jlc_vs_protel_identical": cross_check_ok},
        "warnings": warnings,
    }


def read_actual(
    cli: Any,
    project: ProjectRef,
    *,
    workdir: Path,
    log_prefix: str = "netlist",
) -> dict[str, Any]:
    """调用真实 EDA 读取实际网表；不接受任何外部传入的实际网表。"""
    if not project.schematic_name:
        raise InvalidInputError("project must have a resolved schematic before netlist read")
    js = render_template(
        TEMPLATES / "read_netlist.js",
        Path(workdir) / f"{log_prefix}_read_netlist.js",
        {"__SCHEMATIC_NAME__": project.schematic_name},
    )
    probe = cli.invoke(project.session_id, js, log_name=f"{log_prefix}_read_netlist")
    if not isinstance(probe, dict):
        raise ExecutionModuleError("netlist probe returned a non-object", {"result": probe})
    if not probe.get("ok"):
        raise UnsupportedError(
            "neither sch_Netlist.getNetlist('JLCEDA') nor ('Protel2') returned a netlist",
            {"result": probe},
        )
    actual = build_actual(probe)
    if not actual["nets"] or not actual["pinToNet"]:
        raise UnsupportedError(
            "EDA netlist API returned no connectivity",
            {"warnings": actual.get("warnings"), "sourceApi": actual.get("sourceApi")},
        )
    return actual


def expected_from_plan(plan: dict[str, Any]) -> dict[str, set[str]]:
    return {
        net["name"]: {p["pin"] if isinstance(p, dict) else str(p) for p in net.get("pins") or []}
        for net in plan.get("nets") or []
    }


def compare(
    expected: dict[str, set[str]],
    actual_nets: dict[str, set[str]],
    actual_pin_to_net: dict[str, str | None],
) -> dict[str, Any]:
    anomalies: dict[str, list[Any]] = {
        "SHORT": [], "OPEN": [], "FLOATING": [], "UNKNOWN_PIN": [],
        "EXTRA_NET": [], "MISSING_NET": [], "NAME_MISMATCH": [],
    }
    records: list[dict[str, Any]] = []
    expected_union = set().union(*expected.values()) if expected else set()

    for exp_net, exp_pins in expected.items():
        groups: dict[str | None, set[str]] = {}
        for pin in sorted(exp_pins):
            groups.setdefault(actual_pin_to_net.get(pin), set()).add(pin)
        nonempty = {name: pins for name, pins in groups.items() if name}
        floating_pins = sorted(groups.get(None) or [])
        rec: dict[str, Any] = {
            "expectedNet": exp_net, "expectedPins": sorted(exp_pins), "actualNet": None,
            "actualPins": [], "missingPins": [], "extraPins": [], "floatingPins": floating_pins,
            "status": "UNKNOWN",
        }
        if not nonempty:
            if len(exp_pins) > 1:
                rec["status"] = "OPEN"
                rec["missingPins"] = sorted(exp_pins)
                rec["actualNets"] = []
                anomalies["OPEN"].append({"expectedNet": exp_net, "actualNets": [], "reason": "all pins floating"})
            else:
                rec["status"] = "FLOATING"
            anomalies["FLOATING"].extend(floating_pins)
            anomalies["MISSING_NET"].append(exp_net)
            records.append(rec)
            continue
        if len(nonempty) > 1 or floating_pins:
            rec["status"] = "OPEN"
            rec["actualNets"] = sorted(nonempty)
            rec["missingPins"] = sorted(set().union(*(nonempty[n] for n in nonempty)) ^ set(exp_pins)) or floating_pins
            anomalies["OPEN"].append({"expectedNet": exp_net, "actualNets": sorted(nonempty)})
            if floating_pins:
                anomalies["FLOATING"].extend(floating_pins)
            records.append(rec)
            continue
        actual_net = next(iter(nonempty))
        actual_pins = set(actual_nets.get(actual_net) or set())
        missing = sorted(exp_pins - actual_pins)
        extra = sorted(actual_pins - exp_pins)
        rec["actualNet"] = actual_net
        rec["actualPins"] = sorted(actual_pins)
        rec["missingPins"] = missing
        rec["extraPins"] = extra
        if not missing and not extra:
            rec["status"] = "MATCH"
            if actual_net != exp_net:
                rec["status"] = "MATCH_NAME_MISMATCH"
                anomalies["NAME_MISMATCH"].append({"expectedNet": exp_net, "actualNet": actual_net})
        else:
            rec["status"] = "MISMATCH"
            if missing:
                anomalies["OPEN"].append({"expectedNet": exp_net, "missingPins": missing})
            if extra:
                anomalies["SHORT"].append({"expectedNet": exp_net, "actualNet": actual_net, "extraPins": extra})
        records.append(rec)

    unknown_pins = sorted(set(actual_pin_to_net) - expected_union)
    if unknown_pins:
        anomalies["UNKNOWN_PIN"].extend(unknown_pins)
    matched_actual_names = {r["actualNet"] for r in records if r["status"].startswith("MATCH") and r.get("actualNet")}
    extra_nets = sorted(set(actual_nets) - set(expected) - matched_actual_names)
    if extra_nets:
        anomalies["EXTRA_NET"].extend(extra_nets)

    counts = {code: len(items) for code, items in anomalies.items()}
    all_match = all(r["status"].startswith("MATCH") for r in records)
    passed = bool(
        all_match
        and counts["SHORT"] == 0 and counts["OPEN"] == 0 and counts["FLOATING"] == 0
        and counts["UNKNOWN_PIN"] == 0 and counts["EXTRA_NET"] == 0 and counts["MISSING_NET"] == 0
        and len(actual_nets) == len(expected)
    )
    return {
        "schema": "ExpectedVsActual.v1",
        "rule": "N_actual(net) == N_expected(net)，逐网络逐引脚集合相等",
        "expectedNetCount": len(expected),
        "actualNetCount": len(actual_nets),
        "expectedPinCount": len(expected_union),
        "actualPinCount": len(actual_pin_to_net),
        "nets": records,
        "anomalies": anomalies,
        "summary": counts,
        "pass": passed,
    }


def validate(
    cli: Any,
    project: ProjectRef,
    expected_plan: dict[str, Any],
    *,
    workdir: Path,
    log_prefix: str = "netlist",
) -> dict[str, Any]:
    expected = expected_from_plan(expected_plan)
    if not expected:
        raise InvalidInputError("expected netlist plan has no nets")
    actual = read_actual(cli, project, workdir=workdir, log_prefix=log_prefix)
    actual_sets = {k: set(v) for k, v in actual["nets"].items()}
    comparison = compare(expected, actual_sets, actual["pinToNet"])
    return {"actual": actual, "comparison": comparison, "ok": bool(comparison["pass"])}


def _mid_cross(a: tuple[tuple[float, float], tuple[float, float]], b: tuple[tuple[float, float], tuple[float, float]]) -> tuple[float, float] | None:
    (ax1, ay1), (ax2, ay2) = a
    (bx1, by1), (bx2, by2) = b
    a_h, b_h = ay1 == ay2, by1 == by2
    if a_h == b_h:
        return None
    h, v = (a, b) if a_h else (b, a)
    (hx1, hy), (hx2, _) = h
    (vx, vy1), (_, vy2) = v
    if min(hx1, hx2) + TOL < vx < max(hx1, hx2) - TOL and min(vy1, vy2) + TOL < hy < max(vy1, vy2) - TOL:
        return (float(vx), float(hy))
    return None


def _strict_inside(point: tuple[float, float], seg: tuple[tuple[float, float], tuple[float, float]]) -> bool:
    (x1, y1), (x2, y2) = seg
    px, py = point
    if x1 == x2:
        return abs(px - x1) <= TOL and min(y1, y2) + TOL < py < max(y1, y2) - TOL
    if y1 == y2:
        return abs(py - y1) <= TOL and min(x1, x2) + TOL < px < max(x1, x2) - TOL
    return False


def enumerate_crossings(
    esch2_path: Path,
    wires: list[dict[str, Any]],
    actual_nets: dict[str, set[str]],
    expected: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """枚举全部跨网络内部交点，并核对固定期望子集。"""
    expected = EXPECTED_CROSSINGS_M3_2 if expected is None else expected
    records, groups = parse_esch_lines(esch2_path)
    group_net = {str(w["id"]): w.get("net") for w in wires if w.get("id") and w.get("net")}

    crossings: list[dict[str, Any]] = []
    seen: set[tuple[float, float, str, str]] = set()
    for i in range(len(records)):
        ra = records[i]
        if not is_orthogonal(*ra["segment"]):
            continue
        for j in range(i + 1, len(records)):
            rb = records[j]
            if ra["group"] == rb["group"] or not is_orthogonal(*rb["segment"]):
                continue
            point = _mid_cross(ra["segment"], rb["segment"])
            if point is None:
                continue
            key = (round(point[0], 3), round(point[1], 3), *sorted([str(ra["group"]), str(rb["group"])]))
            if key in seen:
                continue
            seen.add(key)
            net_a, net_b = group_net.get(str(ra["group"])), group_net.get(str(rb["group"]))
            status = "UNKNOWN"
            evidence = ""
            if not net_a or not net_b:
                evidence = f"cannot map lineGroup to net (groupA={ra['group']!r} groupB={rb['group']!r})"
            else:
                pins_a = set(actual_nets.get(net_a) or set())
                pins_b = set(actual_nets.get(net_b) or set())
                if not pins_a or not pins_b:
                    evidence = f"actual netlist lacks members for {net_a!r} or {net_b!r}"
                elif pins_a & pins_b:
                    status = "CONNECTED"
                    evidence = f"actual net pin sets overlap: {sorted(pins_a & pins_b)}"
                else:
                    status = "NOT_CONNECTED"
                    evidence = "different WIRE groups; actual net pin sets remain disjoint"
            crossings.append(
                {
                    "point": [point[0], point[1]],
                    "nets": sorted([n for n in (net_a, net_b) if n]),
                    "lineA": {"id": ra["id"], "groupId": ra["group"], "net": net_a, "segment": ra["segment"]},
                    "lineB": {"id": rb["id"], "groupId": rb["group"], "net": net_b, "segment": rb["segment"]},
                    "status": status,
                    "evidence": evidence,
                }
            )

    contacts: list[dict[str, Any]] = []
    for rec in records:
        for endpoint in rec["segment"]:
            for other in records:
                if other["group"] == rec["group"]:
                    continue
                if _strict_inside(endpoint, other["segment"]):
                    contacts.append(
                        {
                            "point": [endpoint[0], endpoint[1]],
                            "lineGroup": rec["group"],
                            "otherLineGroup": other["group"],
                            "net": group_net.get(str(rec["group"])),
                            "otherNet": group_net.get(str(other["group"])),
                        }
                    )

    expected_checks: list[dict[str, Any]] = []
    for item in expected:
        point = (float(item["point"][0]), float(item["point"][1]))
        match = next(
            (
                c
                for c in crossings
                if abs(c["point"][0] - point[0]) <= TOL
                and abs(c["point"][1] - point[1]) <= TOL
                and set(c["nets"]) == set(item["nets"])
            ),
            None,
        )
        expected_checks.append(
            {
                "id": item["id"],
                "point": item["point"],
                "nets": item["nets"],
                "status": match["status"] if match else "UNKNOWN",
                "matched": match is not None,
                "evidence": match["evidence"] if match else "expected crossing not found in enumerated geometry",
            }
        )

    statuses = [c["status"] for c in crossings] + [c["status"] for c in expected_checks]
    if contacts or any(s == "CONNECTED" for s in statuses):
        verdict = "FAIL"
    elif any(s == "UNKNOWN" for s in statuses):
        verdict = "UNKNOWN"
    else:
        verdict = "PASS"

    return {
        "schema": "CrossoverValidation.v2",
        "source": str(esch2_path),
        "lineRecordCount": len(records),
        "lineGroupCount": len(groups),
        "wireGroupCountViaApi": len(wires),
        "groupNetMap": group_net,
        "crossingCount": len(crossings),
        "crossings": crossings,
        "endpointContacts": contacts,
        "expectedCrossings": expected_checks,
        "verdict": verdict,
    }


__all__ = [
    "EXPECTED_CROSSINGS_M3_2",
    "build_actual",
    "compare",
    "enumerate_crossings",
    "expected_from_plan",
    "parse_jlc",
    "parse_protel",
    "read_actual",
    "validate",
]
