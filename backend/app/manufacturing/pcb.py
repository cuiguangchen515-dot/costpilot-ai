"""PCB 中间交付物：布局、贴片坐标、自动布线、铺铜、DRC、Gerber/钻孔。

本模块**不是**嘉立创 EDA PCB 工程生成器。它从真实 ``schematic_plan`` 的器件与
网表生成可检查的中间布局（自动网格摆放 + 焊盘 + 飞线），再对受限 RC 两脚族执行
自动布线与底层 GND 铺铜，并输出 Gerber/钻孔结构校验后的中间制造数据。所有产物
明确标注 ``INTERMEDIATE_NOT_JLCEDA``。
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

PCB_SCHEMA = "P0_PCB_LAYOUT.v1"
DRC_SCHEMA = "P0_PCB_DRC.v1"
MIL_TO_MM = 0.0254
BOARD_MARGIN_MM = 5.0
GRID_PITCH_X_MM = 8.0
GRID_PITCH_Y_MM = 6.0
MAX_COLUMNS = 4
COURTYARD_CLEARANCE_MM = 0.2
PLACEMENT_FIELDS = ["refdes", "mid_x_mm", "mid_y_mm", "rotation_deg", "layer", "footprint", "lcsc_part"]


def natural_key(text: str) -> list[Any]:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text)]


def _plan_inner(plan: dict[str, Any]) -> dict[str, Any]:
    if isinstance(plan.get("binding"), dict):
        return plan["binding"].get("plan") or {}
    return plan


def _footprint_size(name: str) -> tuple[float, float]:
    upper = (name or "").upper()
    for key, size in {
        "C0402": (1.0, 0.5),
        "R0402": (1.0, 0.5),
        "C0603": (1.6, 0.8),
        "R0603": (1.6, 0.8),
        "C0805": (2.0, 1.25),
        "R0805": (2.0, 1.25),
        "C1206": (3.2, 1.6),
        "R1206": (3.2, 1.6),
        "SOT-23": (2.9, 1.3),
        "SOT23": (2.9, 1.3),
        "SOIC-8": (4.9, 3.9),
        "DIP-8": (9.27, 6.35),
    }.items():
        if key in upper:
            return size
    return (2.0, 1.0)


def _rotated_extents(length: float, width: float, rotation_deg: float) -> tuple[float, float]:
    theta = math.radians(rotation_deg)
    return (
        abs(length * math.cos(theta)) + abs(width * math.sin(theta)),
        abs(length * math.sin(theta)) + abs(width * math.cos(theta)),
    )


def _pads_for_component(
    refdes: str, pins: list[dict[str, Any]], length: float, width: float,
    rotation_deg: float, center_x: float, center_y: float, pin_net: dict[str, str],
) -> list[dict[str, Any]]:
    count = max(1, len(pins))
    if count == 2:
        # 两脚无源件：焊盘中心位于本体长度两端，焊盘向外延伸。
        # 不能把两个焊盘放在本体内部，否则 0402/0603 的焊盘会互相重叠，
        # 后续铜层 DRC 会误判为短路。
        offsets = [(-(length / 2), 0.0), ((length / 2), 0.0)]
        pad_size = (0.7, 0.9)
    else:
        cols = 2 if count <= 4 else min(4, count)
        rows = math.ceil(count / cols)
        pitch = min(1.6, max(0.8, min(length / max(cols, 1), width / max(rows, 1))))
        offsets = []
        for index in range(count):
            row, col = divmod(index, cols)
            offsets.append(
                (
                    -((cols - 1) * pitch) / 2 + col * pitch,
                    -((rows - 1) * pitch) / 2 + row * pitch,
                )
            )
        pad_size = (min(0.9, pitch * 0.6), min(0.9, pitch * 0.6))

    theta = math.radians(rotation_deg)
    pads = []
    for index, pin in enumerate(pins or [{"pin": "1"}], start=0):
        dx, dy = offsets[index] if index < len(offsets) else (0.0, 0.0)
        x = center_x + dx * math.cos(theta) - dy * math.sin(theta)
        y = center_y + dx * math.sin(theta) + dy * math.cos(theta)
        pin_no = str(pin.get("pin") or index + 1)
        pad_id = f"{refdes}.{pin_no}"
        pads.append(
            {
                "pad_id": pad_id,
                "pin": pin_no,
                "net": pin_net.get(pad_id, "UNKNOWN"),
                "x_mm": round(x, 4),
                "y_mm": round(y, 4),
                "layer": "TOP",
                "size_mm": [pad_size[0], pad_size[1]],
            }
        )
    return pads


def _rect_overlap(a: dict[str, float], b: dict[str, float], clearance: float = 0.0) -> bool:
    return not (
        a["x2"] + clearance <= b["x1"]
        or b["x2"] + clearance <= a["x1"]
        or a["y2"] + clearance <= b["y1"]
        or b["y2"] + clearance <= a["y1"]
    )


def build_layout(plan: dict[str, Any]) -> dict[str, Any]:
    inner = _plan_inner(plan)
    components = [item for item in (inner.get("components") or []) if isinstance(item, dict)]
    if not components:
        raise ValueError("schematic plan contains no components")
    netlist = inner.get("netlist_plan") or {}
    nets = [item for item in (netlist.get("nets") or []) if isinstance(item, dict)]
    external_nets = set(inner.get("external_nets") or [])
    no_connect = set(inner.get("no_connect") or [])

    pin_net: dict[str, str] = {}
    for net in nets:
        for pin in net.get("pins") or []:
            pin_ref = str(pin.get("pin") or "").strip()
            if pin_ref:
                pin_net[pin_ref] = str(net.get("name") or "UNKNOWN")

    ordered = sorted(
        components, key=lambda item: natural_key(str(item.get("refdes") or item.get("module_id") or ""))
    )
    columns = min(MAX_COLUMNS, len(ordered))
    rows = math.ceil(len(ordered) / columns)
    sized: list[tuple[dict[str, Any], float, float]] = []
    for comp in ordered:
        length, width = _footprint_size(str(comp.get("footprint_name") or ""))
        sized.append((comp, length, width))
    max_length = max(item[1] for item in sized)
    max_width = max(item[2] for item in sized)
    board_width = BOARD_MARGIN_MM * 2 + (columns - 1) * GRID_PITCH_X_MM + max_length
    board_height = BOARD_MARGIN_MM * 2 + (rows - 1) * GRID_PITCH_Y_MM + max_width

    placed: list[dict[str, Any]] = []
    for index, (comp, length, width) in enumerate(sized):
        row, col = divmod(index, columns)
        # 最后一行居中，避免右侧空洞。
        row_items = min(columns, len(sized) - row * columns)
        row_offset = ((columns - row_items) * GRID_PITCH_X_MM) / 2
        center_x = BOARD_MARGIN_MM + max_length / 2 + col * GRID_PITCH_X_MM + row_offset
        center_y = BOARD_MARGIN_MM + max_width / 2 + row * GRID_PITCH_Y_MM
        rotation = float((comp.get("placement") or {}).get("rotation") or 0.0)
        ext_x, ext_y = _rotated_extents(length, width, rotation)
        refdes = str(comp.get("refdes") or comp.get("module_id") or "")
        pads = _pads_for_component(
            refdes,
            list(comp.get("pins") or []),
            length,
            width,
            rotation,
            center_x,
            center_y,
            pin_net,
        )
        placed.append(
            {
                "refdes": refdes,
                "device": str(comp.get("symbol_name") or comp.get("device_key") or "UNKNOWN"),
                "value": str(comp.get("value") or "UNKNOWN"),
                "footprint": str(comp.get("footprint_name") or "UNKNOWN"),
                "lcsc_part": str(comp.get("supplier_part") or "UNKNOWN"),
                "layer": "TOP",
                "mid_x_mm": round(center_x, 4),
                "mid_y_mm": round(center_y, 4),
                "rotation_deg": rotation,
                "courtyard_mm": {
                    "x1": round(center_x - ext_x / 2, 4),
                    "y1": round(center_y - ext_y / 2, 4),
                    "x2": round(center_x + ext_x / 2, 4),
                    "y2": round(center_y + ext_y / 2, 4),
                },
                "schematic_placement": comp.get("placement"),
                "pads": pads,
            }
        )

    net_pads: dict[str, list[str]] = {}
    for comp in placed:
        for pad in comp["pads"]:
            net_pads.setdefault(pad["net"], []).append(pad["pad_id"])

    ratsnest = []
    pad_index = {pad["pad_id"]: pad for comp in placed for pad in comp["pads"]}
    for net, pad_ids in sorted(net_pads.items()):
        if net == "UNKNOWN":
            continue
        for left, right in zip(pad_ids, pad_ids[1:]):
            a, b = pad_index[left], pad_index[right]
            ratsnest.append(
                {
                    "net": net,
                    "from": left,
                    "to": right,
                    "x1_mm": a["x_mm"],
                    "y1_mm": a["y_mm"],
                    "x2_mm": b["x_mm"],
                    "y2_mm": b["y_mm"],
                }
            )

    return {
        "schema": PCB_SCHEMA,
        "mode": "INTERMEDIATE_NOT_JLCEDA",
        "source": "schematic_plan components + netlist_plan",
        "board": {
            "shape": "RECTANGLE",
            "width_mm": round(board_width, 4),
            "height_mm": round(board_height, 4),
            "outline_mm": [
                [0.0, 0.0],
                [round(board_width, 4), 0.0],
                [round(board_width, 4), round(board_height, 4)],
                [0.0, round(board_height, 4)],
                [0.0, 0.0],
            ],
            "layers": ["TOP", "BOTTOM"],
        },
        "placement_strategy": "AUTO_GRID_FROM_NETLIST",
        "components": placed,
        "nets": [
            {"name": net, "pads": pads}
            for net, pads in sorted(net_pads.items())
            if net != "UNKNOWN"
        ],
        "ratsnest": ratsnest,
        "routing_status": "RATSNEST_ONLY",
        "external_nets": sorted(external_nets),
        "no_connect": sorted(no_connect),
        "limitations": [
            "中间布局，不是嘉立创 EDA PCB 工程",
            "未生成铜层走线/过孔/铺铜，仅飞线",
            "封装焊盘为按封装尺寸推导的简化几何，不是厂商真实焊盘栈",
            "未执行 EDA 级 DRC/ERC；drc.json 为放置级基础检查",
        ],
    }


def run_drc(layout: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(check_id: str, status: str, message: str, detail: Any = None) -> None:
        checks.append({"check_id": check_id, "status": status, "message": message, "detail": detail})

    board = layout["board"]
    if board["width_mm"] > 0 and board["height_mm"] > 0:
        add("BOARD_OUTLINE", "PASS", "板框尺寸为正数")
    else:
        add("BOARD_OUTLINE", "FAIL", "板框尺寸必须为正数")

    refs = [comp["refdes"] for comp in layout["components"]]
    duplicates = sorted({ref for ref in refs if refs.count(ref) > 1})
    add("DUPLICATE_REFDES", "FAIL" if duplicates else "PASS",
        f"重复位号: {duplicates}" if duplicates else "位号唯一", duplicates)

    missing_footprint = [comp["refdes"] for comp in layout["components"] if not comp.get("footprint") or comp["footprint"] == "UNKNOWN"]
    add("MISSING_FOOTPRINT", "FAIL" if missing_footprint else "PASS",
        f"缺封装: {missing_footprint}" if missing_footprint else "全部器件有封装", missing_footprint)

    outside = []
    for comp in layout["components"]:
        rect = comp["courtyard_mm"]
        if rect["x1"] < 0 or rect["y1"] < 0 or rect["x2"] > board["width_mm"] or rect["y2"] > board["height_mm"]:
            outside.append(comp["refdes"])
    add("COMPONENT_INSIDE_BOARD", "FAIL" if outside else "PASS",
        f"超出板框: {outside}" if outside else "全部器件在板框内", outside)

    overlaps = []
    comps = layout["components"]
    for i, left in enumerate(comps):
        for right in comps[i + 1:]:
            if _rect_overlap(left["courtyard_mm"], right["courtyard_mm"], COURTYARD_CLEARANCE_MM):
                overlaps.append([left["refdes"], right["refdes"]])
    add("COURTYARD_OVERLAP", "FAIL" if overlaps else "PASS",
        f"间距不足: {overlaps}" if overlaps else " courtyard 间距满足", overlaps)

    net_names = {net["name"] for net in layout["nets"]}
    unknown_pads = [
        pad["pad_id"] for comp in comps for pad in comp["pads"] if pad["net"] == "UNKNOWN"
    ]
    add("PAD_NET_ASSIGNMENT", "FAIL" if unknown_pads else "PASS",
        f"未分配网络的焊盘: {unknown_pads}" if unknown_pads else "全部焊盘已分配网络", unknown_pads)

    orphan_nets = sorted(net_names - {pad["net"] for comp in comps for pad in comp["pads"]})
    add("NET_WITHOUT_PAD", "FAIL" if orphan_nets else "PASS",
        f"无焊盘网络: {orphan_nets}" if orphan_nets else "每个网络都有焊盘", orphan_nets)

    external = set(layout.get("external_nets") or [])
    no_connect = set(layout.get("no_connect") or [])

    def _is_no_connect(pads: list[str]) -> bool:
        return bool(pads) and all(pad in no_connect for pad in pads)

    single_pin = [
        net["name"] for net in layout["nets"]
        if len(net["pads"]) < 2 and net["name"] not in external and not _is_no_connect(net["pads"])
    ]
    add("SINGLE_PAD_NET", "FAIL" if single_pin else "PASS",
        f"非外部单焊盘网络: {single_pin}" if single_pin else "单焊盘网络均为外部网络", single_pin)

    unrouted = [net["name"] for net in layout["nets"] if len(net["pads"]) >= 2]
    add("ROUTING", "WARN" if unrouted else "PASS",
        f"仅飞线，未布线网络: {unrouted}" if unrouted else "无待布线网络", unrouted)

    errors = [check for check in checks if check["status"] == "FAIL"]
    warnings = [check for check in checks if check["status"] == "WARN"]
    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    return {
        "schema": DRC_SCHEMA,
        "scope": "PLACEMENT_LEVEL",
        "status": status,
        "checks": checks,
        "summary": {
            "checks": len(checks),
            "passed": sum(1 for check in checks if check["status"] == "PASS"),
            "warnings": len(warnings),
            "errors": len(errors),
        },
        "limitations": [
            "仅放置级基础 DRC，不是嘉立创 EDA DRC",
            "未检查铜层间距/线宽/过孔/板边/丝印/阻焊",
        ],
    }


def placement_csv_text(layout: dict[str, Any]) -> str:
    lines = [",".join(PLACEMENT_FIELDS)]
    for comp in layout["components"]:
        row = [
            comp["refdes"],
            f'{comp["mid_x_mm"]:.4f}',
            f'{comp["mid_y_mm"]:.4f}',
            f'{comp["rotation_deg"]:.1f}',
            comp["layer"],
            comp["footprint"],
            comp["lcsc_part"],
        ]
        lines.append(",".join(row))
    return "\n".join(lines) + "\n"


def write_pcb_exports(design_dir: Path, plan: dict[str, Any], source_path: Path | None = None) -> dict[str, Any]:
    source_sha = None
    if source_path and source_path.exists():
        source_sha = hashlib.sha256(source_path.read_bytes()).hexdigest()
    layout = build_layout(plan)
    layout["source_plan_sha256"] = source_sha
    from .fabrication import generate_fabrication
    from .routing import autoroute_layout, run_full_drc

    autoroute_layout(layout)
    drc = run_full_drc(layout)
    out_dir = design_dir / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    layout_path = out_dir / "pcb_layout.json"
    placement_path = out_dir / "placement.csv"
    drc_path = out_dir / "drc.json"
    layout_path.write_text(json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    placement_path.write_text(placement_csv_text(layout), encoding="utf-8", newline="")
    drc_path.write_text(json.dumps(drc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fabrication = generate_fabrication(design_dir, layout)
    return {
        "layout": layout,
        "drc": drc,
        "fabrication": fabrication,
        "files": [str(layout_path), str(placement_path), str(drc_path), *fabrication["files"]],
        "layout_path": layout_path,
        "placement_path": placement_path,
        "drc_path": drc_path,
    }


__all__ = [
    "PCB_SCHEMA",
    "DRC_SCHEMA",
    "build_layout",
    "run_drc",
    "placement_csv_text",
    "write_pcb_exports",
]
