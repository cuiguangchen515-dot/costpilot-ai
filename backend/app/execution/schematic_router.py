"""schematic_router：从真实引脚坐标生成正交导线，并核对落盘几何。

抽取自 M3.2 已验证的 ``plan_wires.py`` / ``verify_wires.py``，保持：
  - 固定布线顺序与网络归属不变；
  - 硬冲突（H1–H5）阻断建线；
  - 规划段数与实际 LINE 图元分开记录（R8）；
  - 不同网络不得共线重叠（R9）。
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable

from .cli import (
    TEMPLATES,
    ExecutionModuleError,
    InvalidInputError,
    ValidationFailedError,
    render_template,
)
from .project_manager import ProjectRef

TOL = 0.25
MIN_CLEARANCE = 10

Point = tuple[float, float]
Segment = tuple[Point, Point]


def pins_from_components(components: Iterable[dict[str, Any]]) -> dict[str, dict[str, Point]]:
    pins: dict[str, dict[str, Point]] = {}
    for comp in components:
        ref = comp.get("refdes")
        if not ref:
            raise InvalidInputError("component is missing refdes", {"component": comp})
        pins[ref] = {
            str(p["pinNumber"]): (float(p["x"]), float(p["y"]))
            for p in comp.get("pins") or []
        }
    if not pins:
        raise InvalidInputError("no component pins available for routing")
    return pins


def nets_from_plan(netlist_plan: dict[str, Any]) -> dict[str, list[str]]:
    nets: dict[str, list[str]] = {}
    for net in netlist_plan.get("nets") or []:
        name = net.get("name")
        if not name:
            raise InvalidInputError("netlist plan contains a net without name", {"net": net})
        members: list[str] = []
        for pin in net.get("pins") or []:
            members.append(pin.get("pin") if isinstance(pin, dict) else str(pin))
        nets[name] = members
    if not nets:
        raise InvalidInputError("netlist plan contains no nets")
    return nets


def P(pins: dict[str, dict[str, Point]], spec: str) -> Point:
    ref, num = spec.split(".")
    try:
        return pins[ref][num]
    except KeyError as exc:
        raise InvalidInputError("netlist references a pin not present on placed components", {"pin": spec}) from exc


def build_routes(pins: dict[str, dict[str, Point]]) -> list[dict[str, Any]]:
    """固定案例的布线计划（与 M3.2 完全一致，顺序不可调整）。"""

    def p(spec: str) -> Point:
        return P(pins, spec)

    return [
        {"net": "N_OUT", "paths": [[p("U1.3"), p("R3.1")]]},
        {"net": "N_LED", "paths": [[p("R3.2"), p("LED1.1")]]},
        {
            "net": "5V",
            "paths": [
                [p("U1.8"), (650.0, -300.0), (700.0, -300.0), p("R1.1")],
                [p("U1.4"), (540.0, -440.0), (670.0, -440.0), (670.0, -380.0), p("U1.8")],
            ],
        },
        {
            "net": "GND",
            "paths": [
                [(210.0, -620.0), (790.0, -620.0)],
                [p("U1.1"), (210.0, -380.0), (210.0, -620.0)],
                [p("LED1.2"), (230.0, -620.0)],
                [p("C1.2"), (460.0, -620.0)],
                [p("C2.2"), (770.0, -620.0)],
            ],
        },
        {
            "net": "N_DIS",
            "paths": [
                [p("U1.7"), (710.0, -390.0), (710.0, -360.0), (740.0, -360.0), p("R1.2")],
                [(710.0, -390.0), p("R2.1")],
            ],
        },
        {"net": "N_CTRL", "paths": [[p("U1.5"), (810.0, -410.0), p("C2.1")]]},
        {
            "net": "N_TRIG",
            "paths": [
                [(420.0, -540.0), (750.0, -540.0)],
                [p("U1.2"), (500.0, -390.0), (500.0, -540.0)],
                [p("U1.6"), (680.0, -400.0), (680.0, -540.0)],
                [p("R2.2"), (750.0, -540.0)],
                [(500.0, -540.0), p("C1.1")],
            ],
        },
    ]


def segments_of(paths: Iterable[list[Point]]) -> list[Segment]:
    segs: list[Segment] = []
    for path in paths:
        for a, b in zip(path, path[1:]):
            segs.append((a, b))
    return segs


def is_orthogonal(a: Point, b: Point) -> bool:
    return a[0] == b[0] or a[1] == b[1]


def point_on_segment(p: Point, s: Segment, tol: float = TOL) -> bool:
    (x1, y1), (x2, y2) = s
    if x1 == x2:
        return abs(p[0] - x1) <= tol and min(y1, y2) - tol <= p[1] <= max(y1, y2) + tol
    if y1 == y2:
        return abs(p[1] - y1) <= tol and min(x1, x2) - tol <= p[0] <= max(x1, x2) + tol
    return False


def dist_point_segment(p: Point, s: Segment) -> float:
    (x1, y1), (x2, y2) = s
    px, py = p
    if x1 == x2:
        return math.hypot(px - x1, py - max(min(y1, y2), min(py, max(y1, y2))))
    if y1 == y2:
        return math.hypot(py - y1, px - max(min(x1, x2), min(px, max(x1, x2))))
    return min(math.hypot(px - x1, py - y1), math.hypot(px - x2, py - y2))


def strictly_inside(p: Point, s: Segment, tol: float = TOL) -> bool:
    if not point_on_segment(p, s, tol):
        return False
    (x1, y1), (x2, y2) = s
    return math.hypot(p[0] - x1, p[1] - y1) > tol and math.hypot(p[0] - x2, p[1] - y2) > tol


def collinear_overlap(a: Segment, b: Segment) -> float:
    (ax1, ay1), (ax2, ay2) = a
    (bx1, by1), (bx2, by2) = b
    if ay1 == ay2 and by1 == by2 and ay1 == by1:
        lo = max(min(ax1, ax2), min(bx1, bx2))
        hi = min(max(ax1, ax2), max(bx1, bx2))
        return max(0.0, hi - lo)
    if ax1 == ax2 and bx1 == bx2 and ax1 == bx1:
        lo = max(min(ay1, ay2), min(by1, by2))
        hi = min(max(ay1, ay2), max(by1, by2))
        return max(0.0, hi - lo)
    return 0.0


def crossing(a: Segment, b: Segment) -> Point | None:
    (ax1, ay1), (ax2, ay2) = a
    (bx1, by1), (bx2, by2) = b
    a_h = ay1 == ay2
    b_h = by1 == by2
    if a_h == b_h:
        return None
    h, v = (a, b) if a_h else (b, a)
    (hx1, hy), (hx2, _) = h
    (vx, vy1), (_, vy2) = v
    x, y = vx, hy
    if min(hx1, hx2) - TOL <= x <= max(hx1, hx2) + TOL and min(vy1, vy2) - TOL <= y <= max(vy1, vy2) + TOL:
        return (float(x), float(y))
    return None


def net_of_pin(pin: str, nets: dict[str, list[str]]) -> str:
    for name, members in nets.items():
        if pin in members:
            return name
    return ""


def precheck(routes: list[dict[str, Any]], pins: dict[str, dict[str, Point]], nets: dict[str, list[str]]) -> dict[str, Any]:
    """H1–H5 硬冲突 + S1 中段交叉软记录（与 M3.2 规则一致）。"""
    hard: list[dict[str, Any]] = []
    soft: list[dict[str, Any]] = []
    warnings: list[str] = []

    route_nets = [r["net"] for r in routes]
    if sorted(route_nets) != sorted(nets):
        hard.append({"code": "H0_NET_COVERAGE", "detail": {"routes": route_nets, "expected": sorted(nets)}})

    net_segments: dict[str, list[Segment]] = {r["net"]: segments_of(r["paths"]) for r in routes}

    for net, segs in net_segments.items():
        for s in segs:
            if s[0] == s[1]:
                hard.append({"code": "H1_ZERO_LENGTH", "net": net, "segment": s})
            elif not is_orthogonal(*s):
                hard.append({"code": "H1_NOT_ORTHOGONAL", "net": net, "segment": s})

    pin_table: dict[str, tuple[Point, str]] = {}
    for ref, pmap in pins.items():
        for num, pt in pmap.items():
            key = f"{ref}.{num}"
            pin_table[key] = (pt, net_of_pin(key, nets))

    min_clearance = float("inf")
    for net, segs in net_segments.items():
        for s in segs:
            for key, (pt, pnet) in pin_table.items():
                if pnet == net:
                    continue
                d = dist_point_segment(pt, s)
                min_clearance = min(min_clearance, d)
                if d < MIN_CLEARANCE - 1e-9:
                    hard.append(
                        {"code": "H2_PIN_CLEARANCE", "net": net, "pin": key, "pin_net": pnet, "distance": d, "segment": s}
                    )

    for net, segs in net_segments.items():
        for s in segs:
            for v in s:
                for onet, osegs in net_segments.items():
                    if onet == net:
                        continue
                    for os in osegs:
                        if point_on_segment(v, os):
                            hard.append(
                                {"code": "H3_VERTEX_ON_FOREIGN_SEGMENT", "net": net, "vertex": v, "foreign_net": onet, "segment": os}
                            )
                            break

    names = list(net_segments)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for sa in net_segments[a]:
                for sb in net_segments[b]:
                    ov = collinear_overlap(sa, sb)
                    if ov > TOL:
                        hard.append({"code": "H4_COLLINEAR_OVERLAP", "nets": [a, b], "overlap": ov, "segments": [sa, sb]})

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            for sa in net_segments[a]:
                for sb in net_segments[b]:
                    x = crossing(sa, sb)
                    if x and strictly_inside(x, sa) and strictly_inside(x, sb):
                        soft.append({"code": "S1_MID_CROSS", "nets": [a, b], "point": x})

    for net, members in nets.items():
        segs = net_segments.get(net, [])
        for pin in members:
            if pin not in pin_table:
                hard.append({"code": "H5_UNKNOWN_PIN", "net": net, "pin": pin})
                continue
            pt, _ = pin_table[pin]
            if not any(point_on_segment(pt, s) for s in segs):
                hard.append({"code": "H5_PIN_NOT_ON_NET", "net": net, "pin": pin, "point": pt})

    def find(parent: list[int], x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(parent: list[int], a: int, b: int) -> None:
        ra, rb = find(parent, a), find(parent, b)
        if ra != rb:
            parent[rb] = ra

    for net, segs in net_segments.items():
        if not segs:
            continue
        parent = list(range(len(segs)))
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                connected = any(point_on_segment(v, segs[j]) for v in segs[i]) or any(
                    point_on_segment(v, segs[i]) for v in segs[j]
                )
                if connected:
                    union(parent, i, j)
        roots = {find(parent, i) for i in range(len(segs))}
        if len(roots) > 1:
            warnings.append(f"{net}: 导线段几何上分为 {len(roots)} 个连通分量（同名 WIRE 组可能不合并）")

    return {
        "ok": len(hard) == 0,
        "hard_conflicts": hard,
        "soft_crossings": soft,
        "warnings": warnings,
        "min_pin_clearance_mil": min_clearance if min_clearance != float("inf") else None,
        "counts": {
            "nets": len(net_segments),
            "segments": sum(len(v) for v in net_segments.values()),
            "paths": sum(len(r["paths"]) for r in routes),
            "soft_crossings": len(soft),
        },
    }


def plan(netlist_plan: dict[str, Any], components: list[dict[str, Any]]) -> dict[str, Any]:
    """从 NetlistPlan + 实际引脚坐标生成 WirePlan。"""
    pins = pins_from_components(components)
    nets = nets_from_plan(netlist_plan)
    routes = build_routes(pins)
    report = precheck(routes, pins, nets)
    if not report["ok"]:
        codes = {c["code"] for c in report["hard_conflicts"]}
        if "H5_UNKNOWN_PIN" in codes:
            raise InvalidInputError(
                "netlist plan references pins not present on placed components",
                {"hard_conflicts": report["hard_conflicts"]},
            )
        raise ExecutionModuleError(
            "wire precheck found hard conflicts; refusing to create wires",
            {"hard_conflicts": report["hard_conflicts"]},
        )
    return {
        "schema": "WirePlan.v1",
        "units": "source-unit (10 mil)",
        "nets": nets,
        "routes": routes,
        "precheck": report,
    }


def create(
    cli: Any,
    project: ProjectRef,
    wire_plan: dict[str, Any],
    *,
    workdir: Path,
    log_prefix: str = "route",
    timeout: float | None = None,
) -> dict[str, Any]:
    """调用真实 EDA 建线，返回规划/实际双记录。"""
    if not project.schematic_name or not project.project_id:
        raise InvalidInputError("project must be resolved before wire creation")
    routes = wire_plan.get("routes") or []
    if not routes:
        raise InvalidInputError("wire plan has no routes")
    js = render_template(
        TEMPLATES / "create_wires.js",
        Path(workdir) / f"{log_prefix}_create_wires.js",
        {
            "__PLAN_JSON__": json.dumps(routes, ensure_ascii=False),
            "__SCHEMATIC_NAME__": project.schematic_name,
            "__PROJECT_ID__": project.project_id,
        },
    )
    result = cli.invoke(project.session_id, js, log_name=f"{log_prefix}_create_wires", timeout=timeout)
    if not isinstance(result, dict):
        raise ExecutionModuleError("wire creation probe returned a non-object", {"result": result})
    calls = result.get("created") or []
    if len(calls) != sum(len(r["paths"]) for r in routes):
        raise ExecutionModuleError(
            "wire creation did not return one record per planned path",
            {"plannedPaths": sum(len(r["paths"]) for r in routes), "created": len(calls), "error": result.get("error")},
        )

    record: dict[str, Any] = {
        "schema": "WireCreationRecord.v1",
        "layer": "WIRE",
        "layerNote": "ISCH_PrimitiveWire 未暴露 layer getter；原理图导线位于默认 WIRE 层",
        "units": "source-unit (10 mil)",
        "plannedPaths": sum(len(r["paths"]) for r in routes),
        "plannedSegments": sum(len(path) - 1 for r in routes for path in r["paths"]),
        "nets": [],
        "ok": True,
    }
    idx = 0
    for route in routes:
        net_entry = {"net": route["net"], "paths": [], "groupIds": [], "apiReturns": []}
        for path in route["paths"]:
            call = calls[idx] if idx < len(calls) else None
            idx += 1
            api_ok = bool((call or {}).get("apiOk"))
            if not api_ok:
                record["ok"] = False
            result_obj = (call or {}).get("result") or {}
            segments = [
                {
                    "start": {"x": a[0], "y": a[1]},
                    "end": {"x": b[0], "y": b[1]},
                    "net": route["net"],
                    "layer": "WIRE",
                }
                for a, b in zip(path, path[1:])
            ]
            net_entry["paths"].append(
                {
                    "pathIndex": len(net_entry["paths"]),
                    "points": path,
                    "segments": segments,
                    "apiOk": api_ok,
                    "apiReturn": result_obj,
                    "error": (call or {}).get("error"),
                }
            )
            if result_obj.get("id"):
                net_entry["groupIds"].append(result_obj["id"])
            net_entry["apiReturns"].append(result_obj)
        record["nets"].append(net_entry)

    if not record["ok"]:
        raise ExecutionModuleError("one or more sch_PrimitiveWire.create calls failed", {"record": record})
    bad_groups = {
        n["net"]: sorted(set(n["groupIds"]))
        for n in record["nets"]
        if len(set(n["groupIds"])) != 1
    }
    if bad_groups:
        raise ValidationFailedError(
            "each net must map to exactly one WIRE group", {"groupIdsByNet": bad_groups}
        )
    for n in record["nets"]:
        for p in n["paths"]:
            for seg in p["segments"]:
                if seg["start"] == seg["end"] or (
                    seg["start"]["x"] != seg["end"]["x"] and seg["start"]["y"] != seg["end"]["y"]
                ):
                    raise ValidationFailedError("planned segment is zero-length or not orthogonal", {"segment": seg})
    record["actualWireGroups"] = len(result.get("afterWires") or [])
    record["actualLinesInApi"] = sum(len(w.get("line") or []) for w in result.get("afterWires") or [])
    return record


def parse_esch_lines(path: Path) -> tuple[list[dict[str, Any]], dict[str, list[Segment]]]:
    """解析落盘 .esch2 的 LINE 记录；lineGroup 才是连通分量。"""
    records: list[list[dict[str, Any]]] = []
    for raw_line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.rstrip()
        if line.endswith("|"):
            line = line[:-1]
        parts: list[dict[str, Any]] = []
        for segment in line.split("||"):
            segment = segment.strip()
            if segment.startswith("{"):
                try:
                    parts.append(json.loads(segment))
                except Exception:
                    pass
        if parts:
            records.append(parts)

    line_records: list[dict[str, Any]] = []
    groups: dict[str, list[Segment]] = {}
    for parts in records:
        head = parts[0]
        if head.get("type") != "LINE":
            continue
        for body in parts[1:]:
            if "lineGroup" not in body:
                continue
            seg = (
                (float(body["startX"]), float(body["startY"])),
                (float(body["endX"]), float(body["endY"])),
            )
            line_records.append({"id": head.get("id"), "group": body["lineGroup"], "segment": seg, **body})
            groups.setdefault(body["lineGroup"], []).append(seg)
    return line_records, groups


def wire_summary(esch2_path: Path, wires: list[dict[str, Any]]) -> dict[str, Any]:
    records, groups = parse_esch_lines(esch2_path)
    diagonals = [r for r in records if not is_orthogonal(*r["segment"])]
    api_groups = [w for w in wires if w.get("id")]
    return {
        "schema": "WireSummary.v1",
        "source": str(esch2_path),
        "lineRecordCount": len(records),
        "lineGroupCount": len(groups),
        "wireGroupCountViaApi": len(api_groups),
        "diagonalCount": len(diagonals),
        "diagonals": [{"id": r["id"], "group": r["group"], "segment": r["segment"]} for r in diagonals],
        "ok": len(records) > 0 and len(diagonals) == 0 and len(api_groups) == len(groups),
    }


def _merge_intervals(segs: list[Segment]) -> dict[tuple[str, float], list[tuple[float, float]]]:
    buckets: dict[tuple[str, float], list[tuple[float, float]]] = {}
    for (x1, y1), (x2, y2) in segs:
        if y1 == y2:
            buckets.setdefault(("H", y1), []).append((min(x1, x2), max(x1, x2)))
        elif x1 == x2:
            buckets.setdefault(("V", x1), []).append((min(y1, y2), max(y1, y2)))
    merged: dict[tuple[str, float], list[tuple[float, float]]] = {}
    for key, intervals in buckets.items():
        intervals = sorted(intervals)
        out: list[tuple[float, float]] = []
        for lo, hi in intervals:
            if out and lo <= out[-1][1] + 1e-9:
                out[-1] = (out[-1][0], max(out[-1][1], hi))
            else:
                out.append((lo, hi))
        merged[key] = out
    return merged


def _covered(seg: Segment, merged: dict[tuple[str, float], list[tuple[float, float]]]) -> bool:
    (x1, y1), (x2, y2) = seg
    if y1 == y2:
        key, lo, hi = ("H", y1), min(x1, x2), max(x1, x2)
    elif x1 == x2:
        key, lo, hi = ("V", x1), min(y1, y2), max(y1, y2)
    else:
        return False
    return any(a - 1e-9 <= lo and hi <= b + 1e-9 for a, b in merged.get(key, []))


def verify_geometry(
    wire_plan: dict[str, Any],
    components: list[dict[str, Any]],
    esch2_path: Path,
    wires: list[dict[str, Any]],
) -> dict[str, Any]:
    """核对规划段是否被实际 LINE 完整覆盖、实际段是否都在规划内、引脚是否落在本网络导线上。"""
    records, groups = parse_esch_lines(esch2_path)
    net_by_id = {str(w["id"]): w.get("net") for w in wires if w.get("id") and w.get("net")}
    pins = pins_from_components(components)
    planned = {r["net"]: segments_of(r["paths"]) for r in wire_plan.get("routes") or []}

    report: dict[str, Any] = {
        "schema": "WireActualVsPlan.v1",
        "source": str(esch2_path),
        "note": "LINE records grouped by lineGroup; not an electrical/netlist validation",
        "wireGroupCountInEsch2": len(groups),
        "wireGroupCountViaApi": len(wires),
        "nets": [],
        "ok": True,
    }
    for route in wire_plan.get("routes") or []:
        net = route["net"]
        ids = [gid for gid, mapped in net_by_id.items() if mapped == net]
        gid = ids[0] if len(ids) == 1 else None
        actual = groups.get(gid, []) if gid else []
        diagonal = [s for s in actual if not is_orthogonal(*s)]
        orthogonal = [s for s in actual if is_orthogonal(*s)]
        psegs = planned[net]
        a_merged = _merge_intervals(orthogonal)
        p_merged = _merge_intervals(psegs)
        planned_not_covered = [s for s in psegs if not _covered(s, a_merged)]
        actual_not_covered = [s for s in orthogonal if not _covered(s, p_merged)]
        pin_checks = []
        for pin in (wire_plan.get("nets") or {}).get(net, []):
            ref, num = pin.split(".")
            pt = pins[ref][num]
            pin_checks.append({"pin": pin, "point": pt, "on_actual_wire": any(point_on_segment(pt, s) for s in orthogonal)})
        entry = {
            "net": net,
            "wireGroupId": gid,
            "plannedSegmentCount": len(psegs),
            "actualLineCount": len(orthogonal),
            "actualDiagonalCount": len(diagonal),
            "plannedFullyCovered": not planned_not_covered,
            "actualWithinPlan": not actual_not_covered,
            "plannedNotCovered": planned_not_covered,
            "actualNotCovered": actual_not_covered,
            "pinChecks": pin_checks,
            "pinsOk": all(x["on_actual_wire"] for x in pin_checks),
        }
        if not (
            gid
            and entry["plannedFullyCovered"]
            and entry["actualWithinPlan"]
            and entry["pinsOk"]
            and entry["actualDiagonalCount"] == 0
        ):
            report["ok"] = False
        report["nets"].append(entry)
    report["lineRecordCount"] = len(records)
    return report


__all__ = [
    "MIN_CLEARANCE",
    "TOL",
    "build_routes",
    "create",
    "crossing",
    "is_orthogonal",
    "nets_from_plan",
    "parse_esch_lines",
    "pins_from_components",
    "plan",
    "point_on_segment",
    "precheck",
    "segments_of",
    "verify_geometry",
    "wire_summary",
]
