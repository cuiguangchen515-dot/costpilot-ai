"""受限电路族的云端自动布线、铺铜与布线后 DRC。

适用范围：**2 个两脚无源器件、最多 2 条两端网络的 RC 低通族**。这是当前
P0 演示案例的真实拓扑。输出是可供核查的中间制造数据，不是嘉立创 EDA PCB
工程；不冒充 EDA 内布线/DRC。

布线策略：顶层曼哈顿通道 + 底层 GND 铺铜；GND 焊盘通过过孔接入底层地平面。
"""
from __future__ import annotations

import heapq
import math
from typing import Any

ROUTING_SCHEMA = "P0_PCB_ROUTING.v1"
FULL_DRC_SCHEMA = "P0_PCB_DRC.v2"
TRACE_WIDTH_MM = 0.5
CLEARANCE_MM = 0.3
GRID_MM = 0.5
VIA_DIAMETER_MM = 0.8
VIA_DRILL_MM = 0.4
POUR_INSET_MM = 0.3
ROUTE_ESCAPE_MM = 1.3
GROUND_VIA_ESCAPE_MM = 2.6
MAX_ROUTED_COMPONENTS = 2
MAX_SIGNAL_NETS = 2


def _find_component(layout: dict[str, Any], pad_id: str) -> dict[str, Any] | None:
    for comp in layout["components"]:
        if any(pad["pad_id"] == pad_id for pad in comp["pads"]):
            return comp
    return None


def _find_pad(layout: dict[str, Any], pad_id: str) -> dict[str, Any] | None:
    for comp in layout["components"]:
        for pad in comp["pads"]:
            if pad["pad_id"] == pad_id:
                return pad
    return None


def _pad_rect(pad: dict[str, Any], expand: float = 0.0) -> dict[str, float]:
    half_x = float(pad["size_mm"][0]) / 2
    half_y = float(pad["size_mm"][1]) / 2
    return {
        "x1": float(pad["x_mm"]) - half_x - expand,
        "y1": float(pad["y_mm"]) - half_y - expand,
        "x2": float(pad["x_mm"]) + half_x + expand,
        "y2": float(pad["y_mm"]) + half_y + expand,
    }


def _expanded_courtyard(comp: dict[str, Any], margin: float) -> dict[str, float]:
    rect = comp["courtyard_mm"]
    return {
        "x1": float(rect["x1"]) - margin,
        "y1": float(rect["y1"]) - margin,
        "x2": float(rect["x2"]) + margin,
        "y2": float(rect["y2"]) + margin,
    }


def _point_in_rect(x: float, y: float, rect: dict[str, float]) -> bool:
    return rect["x1"] <= x <= rect["x2"] and rect["y1"] <= y <= rect["y2"]


def _point_seg_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _segments_intersect(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    ax, ay, bx, by = a
    cx, cy, dx, dy = b

    def orient(px: float, py: float, qx: float, qy: float, rx: float, ry: float) -> float:
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)

    o1 = orient(ax, ay, bx, by, cx, cy)
    o2 = orient(ax, ay, bx, by, dx, dy)
    o3 = orient(cx, cy, dx, dy, ax, ay)
    o4 = orient(cx, cy, dx, dy, bx, by)
    # Collinear but separated segments are not intersections.
    if max(ax,bx) < min(cx,dx) or max(cx,dx) < min(ax,bx) or max(ay,by) < min(cy,dy) or max(cy,dy) < min(ay,by):
        return False
    return (o1 * o2 <= 0) and (o3 * o4 <= 0)


def _seg_seg_distance(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    if _segments_intersect(a, b):
        return 0.0
    return min(
        _point_seg_distance(a[0], a[1], *b),
        _point_seg_distance(a[2], a[3], *b),
        _point_seg_distance(b[0], b[1], *a),
        _point_seg_distance(b[2], b[3], *a),
    )


def _seg_rect_distance(seg: tuple[float, float, float, float], rect: dict[str, float]) -> float:
    ax, ay, bx, by = seg
    if _point_in_rect(ax, ay, rect) or _point_in_rect(bx, by, rect):
        return 0.0
    edges = [
        (rect["x1"], rect["y1"], rect["x2"], rect["y1"]),
        (rect["x2"], rect["y1"], rect["x2"], rect["y2"]),
        (rect["x2"], rect["y2"], rect["x1"], rect["y2"]),
        (rect["x1"], rect["y2"], rect["x1"], rect["y1"]),
    ]
    if any(_segments_intersect(seg, edge) for edge in edges):
        return 0.0
    return min(_seg_seg_distance(seg, edge) for edge in edges)


def _trace_segments(trace: dict[str, Any]) -> list[tuple[float, float, float, float]]:
    points = trace.get("points") or []
    segments = []
    for left, right in zip(points, points[1:]):
        segments.append((float(left[0]), float(left[1]), float(right[0]), float(right[1])))
    return segments


def _escape_point(comp: dict[str, Any], pad: dict[str, Any], distance: float) -> tuple[float, float]:
    dx = float(pad["x_mm"]) - float(comp["mid_x_mm"])
    dy = float(pad["y_mm"]) - float(comp["mid_y_mm"])
    if abs(dx) >= abs(dy):
        return float(pad["x_mm"]) + (distance if dx >= 0 else -distance), float(pad["y_mm"])
    return float(pad["x_mm"]), float(pad["y_mm"]) + (distance if dy >= 0 else -distance)


def _snap(value: float) -> float:
    return round(value / GRID_MM) * GRID_MM


def _grid_range(width: float, height: float) -> tuple[int, int]:
    return int(round(width / GRID_MM)), int(round(height / GRID_MM))


def _blocked(
    x: float,
    y: float,
    layout: dict[str, Any],
    net: str,
    endpoint_pads: set[str],
    traces: list[dict[str, Any]],
    vias: list[dict[str, Any]],
) -> bool:
    board = layout["board"]
    if x < 0.5 or y < 0.5 or x > board["width_mm"] - 0.5 or y > board["height_mm"] - 0.5:
        return True
    margin = TRACE_WIDTH_MM / 2 + CLEARANCE_MM
    for comp in layout["components"]:
        if _point_in_rect(x, y, _expanded_courtyard(comp, margin)):
            return True
    for comp in layout["components"]:
        for pad in comp["pads"]:
            if pad["pad_id"] in endpoint_pads or pad["net"] == net:
                continue
            if _point_in_rect(x, y, _pad_rect(pad, CLEARANCE_MM)):
                return True
    for trace in traces:
        for seg in _trace_segments(trace):
            if _point_seg_distance(x, y, *seg) < TRACE_WIDTH_MM / 2 + trace["width_mm"] / 2 + CLEARANCE_MM:
                return True
    for via in vias:
        if math.hypot(x - via["x_mm"], y - via["y_mm"]) < VIA_DIAMETER_MM / 2 + TRACE_WIDTH_MM / 2 + CLEARANCE_MM:
            return True
    return False


def _astar(
    layout: dict[str, Any],
    net: str,
    start: tuple[float, float],
    goal: tuple[float, float],
    endpoint_pads: set[str],
    traces: list[dict[str, Any]],
    vias: list[dict[str, Any]],
) -> list[tuple[float, float]] | None:
    width, height = _grid_range(layout["board"]["width_mm"], layout["board"]["height_mm"])
    sx, sy = int(round(start[0] / GRID_MM)), int(round(start[1] / GRID_MM))
    gx, gy = int(round(goal[0] / GRID_MM)), int(round(goal[1] / GRID_MM))
    sx, sy = max(0, min(width, sx)), max(0, min(height, sy))
    gx, gy = max(0, min(width, gx)), max(0, min(height, gy))
    start_idx, goal_idx = (sx, sy), (gx, gy)
    cache: dict[tuple[int, int], bool] = {}

    def is_blocked(idx: tuple[int, int]) -> bool:
        if idx not in cache:
            cache[idx] = _blocked(
                idx[0] * GRID_MM, idx[1] * GRID_MM, layout, net, endpoint_pads, traces, vias
            )
        return cache[idx]

    if is_blocked(start_idx) or is_blocked(goal_idx):
        return None

    open_heap: list[tuple[int, int, tuple[int, int]]] = []
    heapq.heappush(open_heap, (abs(sx - gx) + abs(sy - gy), 0, start_idx))
    came: dict[tuple[int, int], tuple[int, int] | None] = {start_idx: None}
    gscore = {start_idx: 0}
    while open_heap:
        _, cost, current = heapq.heappop(open_heap)
        if current == goal_idx:
            path = []
            node: tuple[int, int] | None = current
            while node is not None:
                path.append((node[0] * GRID_MM, node[1] * GRID_MM))
                node = came[node]
            return list(reversed(path))
        if cost > gscore.get(current, 1 << 30):
            continue
        cx, cy = current
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if nx < 0 or ny < 0 or nx > width or ny > height:
                continue
            if (nx, ny) != goal_idx and is_blocked((nx, ny)):
                continue
            tentative = cost + 1
            if tentative < gscore.get((nx, ny), 1 << 30):
                gscore[(nx, ny)] = tentative
                came[(nx, ny)] = current
                heapq.heappush(
                    open_heap, (tentative + abs(nx - gx) + abs(ny - gy), tentative, (nx, ny))
                )
    return None


def _simplify(points: list[tuple[float, float]]) -> list[list[float]]:
    cleaned: list[tuple[float, float]] = []
    for point in points:
        if not cleaned or math.hypot(point[0] - cleaned[-1][0], point[1] - cleaned[-1][1]) > 1e-9:
            cleaned.append(point)
    # 删除 A* 栅格起点造成的小幅回折（pad -> escape -> 反向第一步）。
    index = 1
    while index < len(cleaned) - 1:
        ax, ay = cleaned[index][0] - cleaned[index - 1][0], cleaned[index][1] - cleaned[index - 1][1]
        bx, by = cleaned[index + 1][0] - cleaned[index][0], cleaned[index + 1][1] - cleaned[index][1]
        if ax * bx + ay * by < -1e-9:
            cleaned.pop(index)
            index = max(1, index - 1)
        else:
            index += 1
    changed = True
    while changed and len(cleaned) > 2:
        changed = False
        result = [cleaned[0]]
        for index in range(1, len(cleaned) - 1):
            a, b, c = result[-1], cleaned[index], cleaned[index + 1]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if abs(cross) < 1e-9:
                changed = True
                continue
            result.append(b)
        result.append(cleaned[-1])
        cleaned = result
    return [[round(x, 3), round(y, 3)] for x, y in cleaned]


def _unsupported(layout: dict[str, Any], reason: str) -> dict[str, Any]:
    layout["routing_status"] = "UNSUPPORTED_TOPOLOGY"
    layout["routing"] = {
        "schema": ROUTING_SCHEMA,
        "applicable": False,
        "mode": "CLOUD_AUTOROUTER_INTERMEDIATE_NOT_JLCEDA",
        "reason": reason,
        "traces": [],
        "vias": [],
        "pour": None,
        "stats": {"trace_count": 0, "segment_count": 0, "via_count": 0},
    }
    layout["limitations"].append(f"自动布线未应用：{reason}")
    return layout


def autoroute_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """对受限 RC 族执行真实自动布线；其他拓扑明确标记 UNSUPPORTED_TOPOLOGY。"""
    components = layout.get("components") or []
    if len(components) > MAX_ROUTED_COMPONENTS:
        return _unsupported(layout, f"仅支持 <= {MAX_ROUTED_COMPONENTS} 个两脚无源器件")
    if any(len(comp.get("pads") or []) != 2 for comp in components):
        return _unsupported(layout, "仅支持两脚无源器件")
    multi_pad_nets = [net for net in layout.get("nets") or [] if len(net.get("pads") or []) > 2]
    if multi_pad_nets:
        return _unsupported(layout, f"存在多焊盘网络: {[net['name'] for net in multi_pad_nets]}")
    signal_nets = [
        net["name"] for net in layout.get("nets") or []
        if len(net.get("pads") or []) == 2 and net["name"] not in {"GND", "AGND", "DGND"}
    ]
    if len(signal_nets) > MAX_SIGNAL_NETS:
        return _unsupported(layout, f"两端信号网络超过 {MAX_SIGNAL_NETS} 条")

    board = layout["board"]
    traces: list[dict[str, Any]] = []
    vias: list[dict[str, Any]] = []

    ground_net = next(
        (net["name"] for net in layout.get("nets") or [] if net["name"] in {"GND", "AGND", "DGND"}),
        None,
    )
    if ground_net:
        for net in layout.get("nets") or []:
            if net["name"] != ground_net:
                continue
            for pad_id in net["pads"]:
                comp = _find_component(layout, pad_id)
                pad = _find_pad(layout, pad_id)
                if comp is None or pad is None:
                    continue
                vx, vy = _escape_point(comp, pad, GROUND_VIA_ESCAPE_MM)
                vx = max(0.8, min(board["width_mm"] - 0.8, vx))
                vy = max(0.8, min(board["height_mm"] - 0.8, vy))
                traces.append(
                    {
                        "id": f"T{len(traces) + 1}",
                        "net": ground_net,
                        "layer": "TOP",
                        "width_mm": TRACE_WIDTH_MM,
                        "points": [[round(pad["x_mm"], 3), round(pad["y_mm"], 3)], [round(vx, 3), round(vy, 3)]],
                        "purpose": "GROUND_PAD_TO_VIA",
                    }
                )
                vias.append(
                    {
                        "id": f"V{len(vias) + 1}",
                        "net": ground_net,
                        "x_mm": round(vx, 3),
                        "y_mm": round(vy, 3),
                        "diameter_mm": VIA_DIAMETER_MM,
                        "drill_mm": VIA_DRILL_MM,
                        "layers": ["TOP", "BOTTOM"],
                    }
                )

    for net_name in signal_nets:
        net = next(item for item in layout["nets"] if item["name"] == net_name)
        left_id, right_id = net["pads"][0], net["pads"][1]
        left_comp, right_comp = _find_component(layout, left_id), _find_component(layout, right_id)
        left_pad, right_pad = _find_pad(layout, left_id), _find_pad(layout, right_id)
        if left_comp is None or right_comp is None or left_pad is None or right_pad is None:
            return _unsupported(layout, f"网络 {net_name} 焊盘缺失")
        start = _escape_point(left_comp, left_pad, ROUTE_ESCAPE_MM)
        goal = _escape_point(right_comp, right_pad, ROUTE_ESCAPE_MM)
        start = (_snap(start[0]), _snap(start[1]))
        goal = (_snap(goal[0]), _snap(goal[1]))
        grid_path = _astar(
            layout, net_name, start, goal, {left_id, right_id}, traces, vias
        )
        if grid_path is None:
            return _unsupported(layout, f"网络 {net_name} 无可用布线通道")
        points = (
            [(float(left_pad["x_mm"]), float(left_pad["y_mm"]))]
            + grid_path
            + [(float(right_pad["x_mm"]), float(right_pad["y_mm"]))]
        )
        traces.append(
            {
                "id": f"T{len(traces) + 1}",
                "net": net_name,
                "layer": "TOP",
                "width_mm": TRACE_WIDTH_MM,
                "points": _simplify(points),
                "purpose": "SIGNAL_ROUTE",
            }
        )

    pour = None
    if ground_net:
        inset = POUR_INSET_MM
        pour = {
            "net": ground_net,
            "layer": "BOTTOM",
            "clearance_mm": CLEARANCE_MM,
            "polygon": [
                [round(inset, 3), round(inset, 3)],
                [round(board["width_mm"] - inset, 3), round(inset, 3)],
                [round(board["width_mm"] - inset, 3), round(board["height_mm"] - inset, 3)],
                [round(inset, 3), round(board["height_mm"] - inset, 3)],
                [round(inset, 3), round(inset, 3)],
            ],
            "area_mm2": round((board["width_mm"] - 2 * inset) * (board["height_mm"] - 2 * inset), 3),
            "purpose": "GROUND_PLANE",
        }

    length = sum(
        math.hypot(seg[2] - seg[0], seg[3] - seg[1])
        for trace in traces
        for seg in _trace_segments(trace)
    )
    layout["routing_status"] = "ROUTED"
    layout["routing"] = {
        "schema": ROUTING_SCHEMA,
        "applicable": True,
        "mode": "CLOUD_AUTOROUTER_INTERMEDIATE_NOT_JLCEDA",
        "scope": "RC_LOWPASS_2PIN_2LAYER_MANHATTAN",
        "trace_width_mm": TRACE_WIDTH_MM,
        "clearance_mm": CLEARANCE_MM,
        "grid_mm": GRID_MM,
        "traces": traces,
        "vias": vias,
        "pour": pour,
        "stats": {
            "trace_count": len(traces),
            "segment_count": sum(max(0, len(trace["points"]) - 1) for trace in traces),
            "via_count": len(vias),
            "total_trace_length_mm": round(length, 3),
            "pour_area_mm2": pour["area_mm2"] if pour else 0.0,
        },
    }
    layout["limitations"] = [
        item for item in layout["limitations"]
        if "未生成铜层" not in item and "仅飞线" not in item
    ]
    layout["limitations"].extend(
        [
            "自动布线仅适用于 2 个两脚无源器件、最多 2 条两端网络（当前 RC 低通族）",
            "走线为曼哈顿通道布线，未做阻抗/等长/热设计",
            "焊盘为简化矩形，不是厂商真实焊盘栈",
            "底层 GND 为实心铺铜，未做热焊盘/隔离岛",
        ]
    )
    return layout


class _DSU:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, item: str) -> None:
        self.parent.setdefault(item, item)

    def find(self, item: str) -> str:
        self.add(item)
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, left: str, right: str) -> None:
        self.parent[self.find(left)] = self.find(right)


def _add_check(checks: list[dict[str, Any]], check_id: str, status: str, message: str, detail: Any) -> None:
    checks.append({"check_id": check_id, "status": status, "message": message, "detail": detail})


def run_routing_drc(layout: dict[str, Any]) -> dict[str, Any]:
    """布线后 DRC：连通性、间距、未布线、短路、过孔合法性。"""
    from .copper_drc import inspect_copper
    routing = layout.get("routing") or {}
    vias = routing.get("vias") or []
    checks: list[dict[str, Any]] = []
    result = inspect_copper(layout)
    invalid = result["input_issues"]
    failed_nets = result["failed_nets"]
    checked_nets = result["checked_nets"]
    connected = checked_nets - len(failed_nets)
    unrouted_nets = failed_nets
    shorts = result["shorts"]
    clearance_violations = result["clearances"]
    invalid_vias = result["invalid_vias"]
    def check(name, bad, detail):
        _add_check(checks, name, "FAIL" if bad or invalid else "PASS", name, detail)
    check("COPPER_INPUT", invalid, invalid)
    check("CONNECTIVITY", failed_nets, {"nets_checked": checked_nets, "connected": connected, "failed": len(failed_nets), "failed_nets": failed_nets})
    check("UNROUTED", unrouted_nets, {"count": len(unrouted_nets), "nets": unrouted_nets})
    check("CLEARANCE", clearance_violations or result["edges"], {"violations":len(clearance_violations), "items":clearance_violations, "board_edge":result["edges"]})
    check("SHORT", shorts, {"count":len(shorts), "items":shorts})
    check("VIA", invalid_vias, {"count":len(vias), "invalid":invalid_vias})
    check("ORPHAN_COPPER", result["orphan_copper"], result["orphan_copper"])

    from .pour_guard import inspect_rectangular_pour
    pour_issues = inspect_rectangular_pour(layout) if not invalid else []
    _add_check(checks, "POUR_GEOMETRY", "FAIL" if pour_issues or invalid else "PASS",
               "Solid rectangular intermediate plane geometry only; not native EDA verification", pour_issues)
    errors = [check for check in checks if check["status"] == "FAIL"]
    warnings = [check for check in checks if check["status"] == "WARN"]
    return {
        "schema": FULL_DRC_SCHEMA,
        "scope": "POST_ROUTE",
        "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "checks": checks,
        "summary": {
            "checks": len(checks),
            "passed": sum(1 for check in checks if check["status"] == "PASS"),
            "warnings": len(warnings),
            "errors": len(errors),
            "connectivity": {"nets_checked": checked_nets, "connected": connected, "failed": len(failed_nets)},
            "clearance_violations": len(clearance_violations),
            "unrouted_nets": len(unrouted_nets),
            "shorts": len(shorts),
            "vias": len(vias),
        },
        "limitations": [
            "云端中间布线 DRC，不是嘉立创 EDA 内 DRC",
            "焊盘为简化矩形，间距按推导几何计算",
            "未检查阻抗、载流、热、丝印、阻焊桥",
        ],
    }


def _point_in_polygon(x: float, y: float, polygon: list[list[float]]) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:]):
        if (y1 > y) != (y2 > y):
            x_cross = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < x_cross:
                inside = not inside
    return inside


def run_full_drc(layout: dict[str, Any]) -> dict[str, Any]:
    """放置级 + 布线后 DRC 组合结果。"""
    from .pcb import run_drc

    placement = run_drc(layout)
    placement_checks = [check for check in placement["checks"] if check["check_id"] != "ROUTING"]
    routing = run_routing_drc(layout)
    checks = placement_checks + routing["checks"]
    errors = [check for check in checks if check["status"] == "FAIL"]
    warnings = [check for check in checks if check["status"] == "WARN"]
    return {
        "schema": FULL_DRC_SCHEMA,
        "scope": "POST_ROUTE_COMPOSITE",
        "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
        "checks": checks,
        "summary": {
            "checks": len(checks),
            "passed": sum(1 for check in checks if check["status"] == "PASS"),
            "warnings": len(warnings),
            "errors": len(errors),
            **{key: value for key, value in routing["summary"].items() if key not in {"checks", "passed", "warnings", "errors"}},
        },
        "limitations": placement["limitations"] + routing["limitations"],
    }


__all__ = [
    "ROUTING_SCHEMA",
    "FULL_DRC_SCHEMA",
    "TRACE_WIDTH_MM",
    "CLEARANCE_MM",
    "VIA_DIAMETER_MM",
    "VIA_DRILL_MM",
    "autoroute_layout",
    "run_routing_drc",
    "run_full_drc",
]
