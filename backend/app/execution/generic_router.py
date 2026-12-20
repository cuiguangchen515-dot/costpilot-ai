"""通用正交布线器（M4.4.2）。

与 ``schematic_router`` 中冻结的 555 固定布线并存：
- 本模块按 NetlistPlan + 实际引脚坐标生成通用布线，不依赖具体网络名；
- 仍复用 H1–H5 预检，硬冲突即失败；
- 每个网络使用独立水平干道；引脚先短逃逸离开器件，再垂直接到干道；
- 单引脚外部网络绘制短引线，作为外部接口端点；
- 逃逸列在生成时即检查水平/垂直线段与所有异网引脚的距离 ≥ 11。
"""
from __future__ import annotations

import math
from typing import Any, Iterable

from .cli import InvalidInputError
from .schematic_router import (
    P,
    dist_point_segment,
    nets_from_plan,
    pins_from_components,
    precheck,
)

Point = tuple[float, float]
SAFE_GAP = 15.0
MIN_CLEAR = 11.0


def _centers(components: Iterable[dict[str, Any]]) -> dict[str, Point]:
    centers: dict[str, Point] = {}
    for comp in components:
        ref = comp.get("refdes")
        detail = comp.get("detail") or {}
        position = (comp.get("verification") or {}).get("position") or {}
        x = detail.get("x", position.get("x"))
        y = detail.get("y", position.get("y"))
        if ref is None or x is None or y is None:
            raise InvalidInputError("component is missing refdes or center position", {"component": comp})
        centers[str(ref)] = (float(x), float(y))
    return centers


def _segment_clear(seg: tuple[Point, Point], pins: dict[str, dict[str, Point]], owner: str) -> bool:
    for ref, pmap in pins.items():
        if ref == owner:
            continue
        for point in pmap.values():
            if dist_point_segment(point, seg) < MIN_CLEAR - 1e-9:
                return False
    return True


def _is_two_terminal(component: dict[str, Any]) -> bool:
    return len(component.get("pins") or []) == 2


def _escape_candidates(
    ref: str,
    pin_number: str,
    pins: dict[str, dict[str, Point]],
    centers: dict[str, Point],
    component: dict[str, Any],
) -> Iterable[tuple[list[Point], float, float]]:
    """枚举逃逸路径候选：(路径, 垂直列 x, 逃逸终点 y)。"""
    px, py = P(pins, f"{ref}.{pin_number}")
    cx, cy = centers[ref]
    if _is_two_terminal(component):
        direction = -1 if px <= cx else 1
        for step in range(0, 16):
            column = round(px + direction * (step * 10.0), 3)
            if abs(column - px) < 1e-9:
                yield [(px, py)], column, py
            else:
                yield [(px, py), (column, py)], column, py
        return
    dx, dy = px - cx, py - cy
    if abs(dx) >= abs(dy):
        direction = 1 if dx >= 0 else -1
        for step in range(4, 20):
            column = round(px + direction * (step * 10.0), 3)
            yield [(px, py), (column, py)], column, py
    else:
        direction = 1 if dy >= 0 else -1
        escape_y = round(py + direction * 25.0, 3)
        side = 1 if px >= cx else -1
        for step in range(6, 22):
            column = round(px + side * (step * 10.0), 3)
            yield [(px, py), (px, escape_y), (column, escape_y)], column, escape_y


def _choose_escape(
    ref: str,
    pin_number: str,
    pins: dict[str, dict[str, Point]],
    centers: dict[str, Point],
    component: dict[str, Any],
    trunk_y: float,
    used_x: set[float],
) -> tuple[list[Point], float, float]:
    for path, column, escape_y in _escape_candidates(ref, pin_number, pins, centers, component):
        if any(abs(column - used) < SAFE_GAP for used in used_x):
            continue
        ok = True
        for a, b in zip(path, path[1:]):
            if not _segment_clear((a, b), pins, ref):
                ok = False
                break
        if ok and not _segment_clear(((column, escape_y), (column, trunk_y)), pins, ref):
            ok = False
        if ok:
            used_x.add(column)
            return path, column, escape_y
    raise InvalidInputError(
        "no clearance-safe escape column",
        {"pin": f"{ref}.{pin_number}", "trunk_y": trunk_y},
    )


def build_routes(
    pins: dict[str, dict[str, Point]],
    nets: dict[str, list[str]],
    components: list[dict[str, Any]],
    *,
    trunk_gap: float = 55.0,
    below: bool = True,
) -> list[dict[str, Any]]:
    by_ref = {str(c["refdes"]): c for c in components}
    centers = _centers(components)
    all_ys = [pt[1] for pmap in pins.values() for pt in pmap.values()]
    min_y, max_y = min(all_ys), max(all_ys)
    base_y = min_y - 100.0 if below else max_y + 100.0
    step = trunk_gap if below else -trunk_gap

    routes: list[dict[str, Any]] = []
    used_x: set[float] = set()
    for index, (net, members) in enumerate(sorted(nets.items())):
        trunk_y = round(base_y + step * index, 3)
        paths: list[list[Point]] = []
        columns: list[float] = []
        for spec in members:
            ref, number = spec.split(".")
            if len(members) == 1:
                path, column, escape_y = _choose_escape(
                    ref, number, pins, centers, by_ref[ref], trunk_y, used_x
                )
                px = P(pins, spec)[0]
                if abs(column - px) > 1e-9:
                    direction = 1 if column > px else -1
                else:
                    direction = -1 if px <= centers[ref][0] else 1
                paths.append([*path, (round(column + direction * 80.0, 3), escape_y)])
                continue
            path, column, escape_y = _choose_escape(
                ref, number, pins, centers, by_ref[ref], trunk_y, used_x
            )
            paths.append([*path, (column, trunk_y)])
            columns.append(column)
        if len(members) > 1:
            ref_x = round(min(columns), 3)
            for path in paths:
                last_x, last_y = path[-1]
                if abs(last_x - ref_x) > 1e-9:
                    path.append((ref_x, last_y))
        routes.append({"net": net, "paths": paths})
    return routes


def plan_generic(netlist_plan: dict[str, Any], components: list[dict[str, Any]]) -> dict[str, Any]:
    pins = pins_from_components(components)
    nets = nets_from_plan(netlist_plan)
    last_report: dict[str, Any] | None = None
    for below in (True, False):
        for gap in (55.0, 75.0, 95.0, 120.0):
            try:
                routes = build_routes(pins, nets, components, trunk_gap=gap, below=below)
            except InvalidInputError as exc:
                last_report = {"hard_conflicts": [{"code": "H2_ROUTE_SEARCH", "detail": exc.details}]}
                continue
            report = precheck(routes, pins, nets)
            if report["ok"]:
                return {
                    "schema": "WirePlan.v1",
                    "units": "source-unit (10 mil)",
                    "nets": nets,
                    "routes": routes,
                    "precheck": report,
                }
            last_report = report
    raise InvalidInputError(
        "generic router produced hard conflicts",
        {"hard_conflicts": (last_report or {}).get("hard_conflicts")},
    )


__all__ = ["build_routes", "plan_generic"]
