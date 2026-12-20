"""
CostPilot LDO AMS1117-3.3 JLCEDA .epro2 生成器 (r16)
严格对照 easyeda-api format/ 规范文档
https://github.com/easyeda-dev/easyeda-api/format/

核心纠正 (vs r13-r15):
  - COMPONENT: positionX/positionY/angle (不是 x/y/rotation, 无 yAxisDirection)
  - POUR border + POURED result 两步 (POURED.targetId 引用 POUR)
  - POURED 无 layerId/net (从 POUR border 继承)
  - 所有坐标 MIL 单位, y 向下为负
  - layerId 映射严格对照真实原生样本

Author: CostPilot-AI r16
Date: 2026-12-11
"""

from __future__ import annotations
import zipfile
import io
import json
import time
import uuid
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

try:  # package import (backend on sys.path)
    from app.design.quality.ldo_netmap import (
        FOOTPRINT_BODY, FOOTPRINT_PADS, PLACEMENTS, pad_geometry, pad_net_records, power_traces,
        validate_trace_geometry,
    )
except ImportError:  # direct execution: python app/manufacturing/ldo.py
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.design.quality.ldo_netmap import (
        FOOTPRINT_BODY, FOOTPRINT_PADS, PLACEMENTS, pad_geometry, pad_net_records, power_traces,
        validate_trace_geometry,
    )

# =============================================================================
# 版本与常量
# =============================================================================
LDO_RELEASE = "r16"
LDO_VERSION = "V1.0-r16"
EDITOR_VERSION = "4.1.128"
CLIENT_ID = "b1f35166fe0fe388"
BOARD_W_MM = 50.0
BOARD_H_MM = 35.0
MIL_PER_MM = 39.37007874
COPPER_GAP_MM = 0.6  # 铺铜到板框/孔洞净空 (≈23.6mil, ≥10mil)

# layerId 映射 (严格对照真实嘉立创原生样本 + format spec)
LAYER = {
    "TOP": 1, "BOTTOM": 2,
    "TOP_SILK": 3, "BOT_SILK": 4,
    "TOP_SOLDER_MASK": 5, "BOT_SOLDER_MASK": 6,
    "TOP_PASTE_MASK": 7, "BOT_PASTE_MASK": 8,
    "TOP_ASSEMBLY": 9, "BOT_ASSEMBLY": 10,
    "OUTLINE": 11,
    "MULTI": 12,
    "DOCUMENT": 13,
    "MECHANICAL": 14,
    "INNER1": 15, "INNER2": 16, "INNER3": 17, "INNER4": 18,
    "HOLE": 47,
}

# 板框 POLY (layerId=11) — 单位 MIL, y 向下为负
# board: x=[0, 1968.50], y=[-1377.95, 0]
BOARD_OUTLINE_MIL = [0.0, -0.0, "L",
                     BOARD_W_MM * MIL_PER_MM, -0.0,
                     BOARD_W_MM * MIL_PER_MM, -BOARD_H_MM * MIL_PER_MM,
                     0.0, -BOARD_H_MM * MIL_PER_MM,
                     0.0, -0.0]

# =============================================================================
# 工具函数
# =============================================================================
def _mil(mm: float) -> float:
    return round(mm * MIL_PER_MM, 4)

def _neg_y(mm: float) -> float:
    """PCB 坐标系 y 向下为负"""
    return round(-mm * MIL_PER_MM, 4)

def _uuid() -> str:
    return uuid.uuid4().hex[:16]

def _polygon_rect_mil(x1_mil, y1_mil, x2_mil, y2_mil) -> list:
    """
    矩形 polygon path (flat format)
    嘉立创 path 格式: [startX, startY, "L", p1X, p1Y, p2X, p2Y, p3X, p3Y, p1X, p1Y]
    注意: 闭合必须回到起点
    y 向下为负, y 值是负的
    """
    # 规范化坐标（y 已经是负的）
    xs = sorted([x1_mil, x2_mil])
    ys = sorted([y1_mil, y2_mil])  # 从小到大: 更负的在前
    # 4 corners in order: (xmin,ymax=less negative) → (xmax,ymax) → (xmax,ymin) → (xmin,ymin)
    # 顺时针（外框方向）
    return [
        xs[0], ys[1], "L",     # bottom-left (less negative y)
        xs[1], ys[1],          # bottom-right
        xs[1], ys[0],          # top-right (more negative y)
        xs[0], ys[0],          # top-left
        xs[0], ys[1],          # close
    ]

def _rect_from_center_mil(cx_mil, cy_mil, w_mil, h_mil, clearance_mil=0) -> list:
    """矩形 polygon path，从中心+宽高+净空"""
    x1 = cx_mil - w_mil / 2 - clearance_mil
    x2 = cx_mil + w_mil / 2 + clearance_mil
    y1 = cy_mil - h_mil / 2 - clearance_mil
    y2 = cy_mil + h_mil / 2 + clearance_mil
    return _polygon_rect_mil(x1, y1, x2, y2)

# =============================================================================
# docType 行生成器
# =============================================================================
def _line(type_name: str, outer: dict, inner: dict) -> str:
    head = {"type": type_name, **outer}
    return json.dumps(head, ensure_ascii=False) + "||" + json.dumps(inner, ensure_ascii=False) + "|"

def _dhead(doc_type: str, ticket: int = 1, uuid_str: Optional[str] = None) -> str:
    u = uuid_str or _uuid()
    return _line("DOCHEAD", {"ticket": ticket},
                 {"docType": doc_type, "uuid": u, "client": CLIENT_ID,
                  "updateTime": int(time.time() * 1000),
                  "version": int(time.time() * 1000),
                  "editVersion": EDITOR_VERSION})

def _meta(ticket: int, title: str, description: str = "") -> str:
    return _line("META", {"ticket": ticket, "id": "META"},
                 {"title": title, "description": description,
                  "tags": "[]", "source": "", "docType": 1})

# =============================================================================
# 核心 build_jlc_epro2 — LDO AMS1117-3.3
# =============================================================================
def build_jlc_epro2(layers: int, out_path: Path, *, model_bindings: Optional[Dict[str, str]] = None,
                    native_poured: Optional[Dict[int, list]] = None) -> Path:
    """
    构建嘉立创 epro2 工程 (LDO AMS1117-3.3, 指定层数)
    layers: 2, 4, or 6
    model_bindings: refdes -> 真实 3D 模型 UUID（必须来自原生器件库查询）
    native_poured: layerId -> 原生 rebuildCopperRegions 回读后的填充路径；
                   未提供时不写 POURED，禁止伪造铺铜结果。
    """
    epro2_name = f"LDO_AMS1117_3V3_{layers}L_{LDO_VERSION.split('-r')[-1]}.epro2"
    project_title = f"CostPilot_LDO_AMS1117_3V3_{layers}L_{LDO_VERSION}"

    # 收集所有 .epru 行
    all_lines: List[str] = []
    ticket_counter = [1]  # mutable counter

    def t() -> int:
        ticket_counter[0] += 1
        return ticket_counter[0]

    # ------------------------------------------------------------------
    # FOOTPRINT docs (5 个: CONN-2P, C0805, SOT-223, MountingHole, Fiducial)
    # ------------------------------------------------------------------
    # 简化：用 format spec 的 PAD + REGION(SHAPE) 结构
    
    def _footprint_doc(name: str, pads_info: List[dict]) -> List[str]:
        ft_lines = []
        ft_uuid = _uuid()
        ft_lines.append(_dhead("FOOTPRINT", t(), ft_uuid))
        ft_lines.append(_meta(t(), name))
        # PAD entries (relative coords in mil)
        for pi, p in enumerate(pads_info):
            pad_id = f"ft_{name}_{pi}"
            hole = p.get("hole")
            default_pad = ["ROUND", p["w_mil"], p["h_mil"]]
            hole_spec = ["ROUND", hole * MIL_PER_MM, hole * MIL_PER_MM] if hole else None
            pad_inner = {
                "partitionId": None,
                "groupId": 0,
                "locked": False,
                "zIndex": 6.0,
                "netName": "",
                "layerId": 0,
                "num": str(p.get("num", pi + 1)),
                "centerX": _mil(p["dx_mm"]),
                "centerY": _neg_y(p["dy_mm"]),
                "padAngle": 0,
                "hole": hole_spec,
                "defaultPad": default_pad,
                "specialPad": [],
                "padOffsetX": 0, "padOffsetY": 0,
                "relativeAngle": 0,
                "plated": 1 if hole else 0,
                "padType": None,
                "topSolderExpansion": None,
                "bottomSolderExpansion": None,
                "topPasteExpansion": None,
                "bottomPasteExpansion": None,
                "connectMode": None,
                "spokeSpace": None,
                "spokeWidth": None,
                "spokeAngle": None,
            }
            ft_lines.append(_line("PAD", {"ticket": t(), "id": pad_id}, pad_inner))
        # COMPONENT SHAPE (outer body outline on layer 48)
        body_path = _polygon_rect_mil(
            _mil(-pads_info[0]["body_w_mm"] / 2),
            _neg_y(-pads_info[0]["body_h_mm"] / 2),
            _mil(pads_info[0]["body_w_mm"] / 2),
            _neg_y(pads_info[0]["body_h_mm"] / 2),
        )
        ft_lines.append(_line("POLY", {"ticket": t(), "id": f"ft_{name}_shape"}, {
            "partitionId": None, "groupId": 0, "locked": False, "zIndex": 3.0,
            "netName": "", "layerId": 48, "width": 0,
            "path": body_path, "polyType": "NORMAL",
        }))
        # Top silkscreen outline
        ft_lines.append(_line("POLY", {"ticket": t(), "id": f"ft_{name}_silk"}, {
            "partitionId": None, "groupId": 0, "locked": False, "zIndex": 3.0,
            "netName": "", "layerId": 3, "width": 10,
            "path": body_path, "polyType": "NORMAL",
        }))
        return ft_lines

    # 5 footprints — CONN/C0805/SOT pad geometry comes from the shared netmap,
    # so pad-net, traces and pour keep-outs cannot drift from the footprint.
    def _pads_for(footprint: str) -> List[dict]:
        body_w, body_h = FOOTPRINT_BODY[footprint]
        return [
            {"num": num, "dx_mm": dx, "dy_mm": dy, "w_mil": round(w * MIL_PER_MM, 2),
             "h_mil": round(h * MIL_PER_MM, 2), "hole": hole, "body_w_mm": body_w, "body_h_mm": body_h}
            for num, dx, dy, w, h, hole in FOOTPRINT_PADS[footprint]
        ]

    all_lines.extend(_footprint_doc("CONN-2P", _pads_for("CONN-2P")))
    all_lines.extend(_footprint_doc("C0805", _pads_for("C0805")))
    all_lines.extend(_footprint_doc("SOT-223", _pads_for("SOT-223")))
    all_lines.extend(_footprint_doc("MountingHole", [
        {"num": "1", "dx_mm": 0, "dy_mm": 0, "w_mil": 125.98, "h_mil": 125.98, "hole": 3.2, "body_w_mm": 4, "body_h_mm": 4},
    ]))
    all_lines.extend(_footprint_doc("Fiducial", [
        {"num": "1", "dx_mm": 0, "dy_mm": 0, "w_mil": 39.37, "h_mil": 39.37, "hole": None, "body_w_mm": 1, "body_h_mm": 1},
    ]))

    # ------------------------------------------------------------------
    # DEVICE docs (5 个)
    # ------------------------------------------------------------------
    DEVICES = [
        {"refdes": "J1", "uuid": _uuid(), "title": "CONN-TH_HX82002V-2V-2.1_WHITE",
         "lceda_part": "HX82002V-2V-2.1", "sc": "C9900018443", "mpn": "HX82002V-2V-2.1", "footprint": "CONN-TH_HX82002V-2V-2.1_WHITE"},
        {"refdes": "C1", "uuid": _uuid(), "title": "CAP-C0805-CL21A106KAYNNNE",
         "lceda_part": "CL21A106KAYNNNE", "sc": "C15850", "mpn": "CL21A106KAYNNNE", "footprint": "C0805"},
        {"refdes": "U1", "uuid": _uuid(), "title": "LDO_SOT223-AMS1117-3.3",
         "lceda_part": "AMS1117-3.3", "sc": "C6186", "mpn": "AMS1117-3.3", "footprint": "SOT-223-3_TabPin2"},
        {"refdes": "C2", "uuid": _uuid(), "title": "CAP-C0805-CL21A226MAQNNNE",
         "lceda_part": "CL21A226MAQNNNE", "sc": "C45783", "mpn": "CL21A226MAQNNNE", "footprint": "C0805"},
        {"refdes": "J2", "uuid": _uuid(), "title": "CONN-TH_HX82002V-2V-2.1_WHITE_2",
         "lceda_part": "HX82002V-2V-2.1", "sc": "C9900018443", "mpn": "HX82002V-2V-2.1", "footprint": "CONN-TH_HX82002V-2V-2.1_WHITE"},
    ]

    for dev in DEVICES:
        all_lines.append(_dhead("DEVICE", t(), dev["uuid"]))
        all_lines.append(_meta(t(), dev["title"], f"{dev['sc']}; CostPilot-AI r16"))
        all_lines.append(_line("META", {"ticket": t(), "id": dev["uuid"]},
            {"title": dev["title"],
             "description": f"{dev['sc']}; geometry CostPilot r16",
             "tags": ["元件"],
             "images": [],
             "attributes": {
                 "LCSC Part Name": dev["lceda_part"],
                 "Supplier Part": dev["sc"],
                 "Manufacturer": "LCSC" if "CONN" not in dev["title"] else "",
                 "Manufacturer Part": dev["mpn"],
                 "Supplier Footprint": dev["footprint"],
                 "JLCPCB Part Class": "Extended Part",
                 "Datasheet": "",
                 "Supplier": "LCSC",
                 "Add into BOM": "yes",
                 "Convert to PCB": "yes",
                 "Type": "连接器" if "CONN" in dev["title"] else
                        "电容" if "CAP" in dev["title"] else
                        "电源管理" if "LDO" in dev["title"] else "其他",
                 "Name": f"={dev['mpn']}",
                 "Description": "",
                 "Value": "",
                 "3D Model": (model_bindings or {}).get(dev["refdes"], ""),
             },
             "footprint": {"uuid": _uuid(), "layerId": 0},
             "symbol": {"uuid": _uuid()},
             "category": {"uuid": _uuid()},
             "models": ([{"uuid": model_bindings[dev["refdes"]], "title": dev["mpn"]}]
                        if model_bindings and model_bindings.get(dev["refdes"]) else [])}))

    # ------------------------------------------------------------------
    # SCH_PAGE doc — 原理图 + SCH PAGE
    # ------------------------------------------------------------------
    sch_page_uuid = _uuid()
    all_lines.append(_dhead("SCH_PAGE", t(), sch_page_uuid))
    all_lines.append(_meta(t(), project_title, f"CostPilot-AI {LDO_VERSION} LDO AMS1117-3.3"))

    # SCH_PAGE COMPONENT attrs
    schematic_components = [
        ("J1", CONNECTOR_SPN:= "C9900018443", "HX82002V-2V-2.1", "连接器", "VIN"),
        ("J2", "C9900018443", "HX82002V-2V-2.1", "连接器", "VOUT"),
        ("C1", "C15850", "CL21A106KAYNNNE", "电容", "VIN"),
        ("C2", "C45783", "CL21A226MAQNNNE", "电容", "VOUT"),
        ("U1", "C6186", "AMS1117-3.3", "电源管理", ""),
    ]

    for refdes, spn, mpn, ctype, _ in schematic_components:
        comp_uuid = _uuid()
        all_lines.append(_line("COMPONENT", {"ticket": t(), "id": comp_uuid},
            {"partId": f"{refdes}." + _uuid()[:8],
             "x": 0, "y": 0, "rotation": 0, "isMirror": False, "attrs": {}}))
        # ATTRs (parentId is comp_uuid without hyphens? actually first 12 chars)
        pid12 = comp_uuid[:12]
        for key, val in [("Designator", refdes), ("Value", "2P" if "J" in refdes else "AMS1117-3.3" if "U" in refdes else "10uF" if refdes == "C1" else "22uF"),
                        ("Supplier Part", spn), ("Manufacturer Part", mpn),
                        ("Manufacturer", "" if "CONN" in ctype else "Samsung" if "C" in refdes else "AMS"),
                        ("Supplier", "LCSC"), ("Footprint", ""), ("Device", ""),
                        ("Channel ID", "$1"), ("Unique ID", _uuid()[:4]),
                        ("Add into BOM", "yes"), ("Convert to PCB", "yes"),
                        ("Type", ctype)]:
            all_lines.append(_line("ATTR", {"ticket": t(), "id": _uuid()},
                {"x": None, "y": None, "rotation": 0, "fontSize": 10.0,
                 "align": "CENTER_MIDDLE", "key": key, "value": val,
                 "keyVisible": False, "valueVisible": False,
                 "parentId": pid12}))
    # Title block ATTRs
    title_pid = _uuid()[:12]
    for key, val in [("@Project Name", project_title), ("Version", LDO_VERSION),
                    ("@Board Name", "LDO_AMS1117_3V3"), ("@Page No", "1"),
                    ("@Page Count", "1"), ("Company", "CostPilot-AI")]:
        all_lines.append(_line("ATTR", {"ticket": t(), "id": _uuid()},
            {"x": None, "y": None, "rotation": 0, "fontSize": 10.0,
             "align": "CENTER_MIDDLE", "key": key, "value": val,
             "keyVisible": False, "valueVisible": False, "parentId": title_pid}))

    # ------------------------------------------------------------------
    # PCB doc — 这是核心!
    # ------------------------------------------------------------------
    all_lines.append(_dhead("PCB", t(), _uuid()))
    all_lines.append(_meta(t(), project_title, f"CostPilot-AI {LDO_VERSION} LDO AMS1117-3.3 PCB"))
    all_lines.append(_line("PRIMITIVE", {"ticket": t(), "id": '["PRIMITIVE","ALL"]'},
                 {"display": True, "pick": False}))
    all_lines.append(_line("CANVAS", {"ticket": t(), "id": "CANVAS"},
                 {"originX": 0, "originY": 0, "unit": "mil",
                  "gridXSize": 5, "gridYSize": 5, "snapXSize": 5, "snapYSize": 5}))

    # --- LAYER 定义 (从 layerId=1 到最大层, 只启用需要的层) ---
    def _emit_layer(layer_id: int, layer_type: str, layer_name: str, use: bool = True):
        status = 3 if use else 1  # 3 = used + displayed
        colors = {
            "TOP": ("#ff0000", "#7f0000"), "BOTTOM": ("#0000ff", "#00007f"),
            "TOP_SILK": ("#ffcc00", "#7f6600"), "BOT_SILK": ("#66cc33", "#336619"),
            "TOP_SOLDER_MASK": ("#800080", "#404040"), "BOT_SOLDER_MASK": ("#aa00ff", "#55007f"),
            "TOP_PASTE_MASK": ("#808080", "#404040"), "BOT_PASTE_MASK": ("#800000", "#400000"),
            "OUTLINE": ("#ff00ff", "#7f007f"), "MULTI": ("#c0c0c0", "#606060"),
            "INNER": ("#999966", "#4c4c33"), "HOLE": ("#222222", "#111111"),
        }
        color_tuple = colors.get(layer_type, colors["INNER"])
        all_lines.append(_line("LAYER", {"ticket": t(), "id": f'["LAYER",{layer_id}]'},
                     {"layerId": layer_id, "layerType": layer_type, "layerName": layer_name,
                      "use": use, "show": True, "locked": False,
                      "activeColor": color_tuple[0],
                      "activateTransparency": 1,
                      "inactiveColor": color_tuple[1],
                      "inactiveTransparency": 0.5}))

    # 必须的层
    _emit_layer(LAYER["TOP"], "TOP", "Top Layer")
    _emit_layer(LAYER["BOTTOM"], "BOTTOM", "Bottom Layer")
    _emit_layer(LAYER["TOP_SILK"], "TOP_SILK", "Top Silkscreen Layer")
    _emit_layer(LAYER["BOT_SILK"], "BOT_SILK", "Bottom Silkscreen Layer", False)
    _emit_layer(LAYER["TOP_SOLDER_MASK"], "TOP_SOLDER_MASK", "Top Solder Mask Layer")
    _emit_layer(LAYER["BOT_SOLDER_MASK"], "BOT_SOLDER_MASK", "Bottom Solder Mask Layer", False)
    _emit_layer(LAYER["TOP_PASTE_MASK"], "TOP_PASTE_MASK", "Top Paste Mask Layer")
    _emit_layer(LAYER["BOT_PASTE_MASK"], "BOT_PASTE_MASK", "Bottom Paste Mask Layer", False)
    _emit_layer(LAYER["OUTLINE"], "OUTLINE", "Board Outline Layer")
    _emit_layer(LAYER["MULTI"], "MULTI", "Multi-Layer")
    # 内层 (4/6 层板)
    inner_count = max(layers - 2, 0)
    for i in range(inner_count):
        _emit_layer(15 + i, "SIGNAL", f"Inner{i+1}")
    _emit_layer(LAYER["HOLE"], "HOLE", "Hole Layer")

    # --- 板框 POLY (layerId=11) ---
    all_lines.append(_line("POLY", {"ticket": t(), "id": "board_outline"}, {
        "partitionId": None, "groupId": 0, "locked": False, "zIndex": -1,
        "netName": "", "layerId": LAYER["OUTLINE"], "width": 10,
        "path": BOARD_OUTLINE_MIL, "polyType": "NORMAL"}))

    # --- PCB COMPONENT 放置 (positionX/positionY/angle — format spec!) ---
    # 坐标 mm → mil, y 负向
    pcb_components = [
        (refdes, footprint, x_mm, y_mm, angle, LAYER["TOP"])
        for refdes, (footprint, x_mm, y_mm, angle) in PLACEMENTS.items()
    ]

    pcb_comp_ids = {}  # refdes → component_id
    for refdes, fp_name, x_mm, y_mm, angle, lid in pcb_components:
        cid = f"pcb_{refdes}"
        pcb_comp_ids[refdes] = cid
        all_lines.append(_line("COMPONENT", {"ticket": t(), "id": cid}, {
            "partitionId": "", "groupId": 0, "locked": False, "zIndex": -1,
            "layerId": lid,
            "positionX": _mil(x_mm),
            "positionY": _neg_y(y_mm),
            "angle": angle,
            "attrs": {
                "Reuse Block": "", "Group ID": "",
                "Channel ID": "$1", "Unique ID": _uuid()[:6]
            }}))

    # Mounting holes (COMPONENT of type MountingHole)
    mh_positions = [(3, 3), (47, 3), (3, 32), (47, 32)]
    for mh_idx, (hx, hy) in enumerate(mh_positions, 1):
        cid = f"pcb_MH{mh_idx}"
        pcb_comp_ids[f"MH{mh_idx}"] = cid
        all_lines.append(_line("COMPONENT", {"ticket": t(), "id": cid}, {
            "partitionId": "", "groupId": 0, "locked": False, "zIndex": -1,
            "layerId": LAYER["TOP"],
            "positionX": _mil(hx),
            "positionY": _neg_y(hy),
            "angle": 0, "attrs": {}}))

    # --- PAD_NET mapping (derived from the shared LDO net contract) ---
    padnets = pad_net_records()
    for refdes, padnum, net in padnets:
        all_lines.append(_line("PAD_NET", {"ticket": t(), "id": f"{pcb_comp_ids[refdes]}_p{padnum}"},
                     {"padNum": padnum, "padNet": net}))

    # --- 电源走线 (由共享网表和真实焊盘坐标推导；GND 由铺铜连接) ---
    trace_check = validate_trace_geometry()
    if trace_check["status"] != "PASS":
        raise ValueError(f"derived power trace geometry invalid: {trace_check['issues']}")
    traces = []
    for seg in power_traces():
        sx, sy = seg["start"]
        ex, ey = seg["end"]
        traces.append(("LAYER_1", seg["net"], _mil(sx), _neg_y(sy), _mil(ex), _neg_y(ey)))
    for lid, net, sx, sy, ex, ey in traces:
        all_lines.append(_line("LINE", {"ticket": t(), "id": _uuid()}, {
            "partitionId": "", "groupId": 0, "locked": False, "zIndex": 1.0,
            "netName": net, "layerId": int(lid.split("_")[1]),
            "startX": sx, "startY": sy, "endX": ex, "endY": ey,
            "width": 10.0}))

    # --- VIAS (4 层以上用) ---
    # 简单 GND via 阵列
    if layers >= 4:
        gnd_via_positions = [
            (3.0, 5.0), (3.0, 30.0), (47.0, 5.0), (47.0, 30.0),
            (25.0, 5.0), (25.0, 30.0), (12.0, 10.0), (38.0, 10.0),
        ]
        for vx_mm, vy_mm in gnd_via_positions:
            all_lines.append(_line("VIA", {"ticket": t(), "id": _uuid()}, {
                "partitionId": "", "groupId": 0, "locked": False, "zIndex": 2.0,
                "netName": "GND", "ruleName": "default",
                "centerX": _mil(vx_mm), "centerY": _neg_y(vy_mm),
                "holeDiameter": 23.62, "viaDiameter": 55.12,
                "viaType": 0, "topSolderExpansion": None, "bottomSolderExpansion": None,
                "unusedInnerLayers": []}))

    # ==================================================================
    # POUR + POURED — 铺铜核心! (format spec: POUR border first, POURED result second)
    # ==================================================================
    # 板框 mil bounds
    BX_MIN, BX_MAX = 0.0, BOARD_W_MM * MIL_PER_MM
    BY_MIN, BY_MAX = -BOARD_H_MM * MIL_PER_MM, 0.0  # y 负向

    # 外框内缩 (gap = COPPER_GAP_MM → mil)
    GAP_MIL = _mil(COPPER_GAP_MM)  # ≈23.62mil ≥10mil

    pour_outer = _polygon_rect_mil(
        BX_MIN + GAP_MIL, BY_MIN + GAP_MIL,
        BX_MAX - GAP_MIL, BY_MAX - GAP_MIL
    )

    # --- 生成孔洞: 每个异网 pad + mounting hole (坐标来自共享焊盘几何) ---
    # PCB 上的焊盘绝对坐标 (mm) → mil (y 负向)
    _pad_nets = {f"{r}.{n}": net for r, n, net in padnets}
    pcb_pads_mm = [
        (_pad_nets[pid], pad["x"], pad["y"], pad["w"], pad["h"], pad["hole"])
        for pid, pad in pad_geometry().items()
    ]

    # Mounting holes (总是需要避让)
    for hx_mm, hy_mm in mh_positions:
        pcb_pads_mm.append(("MH", hx_mm, hy_mm, 3.2, 3.2, 3.2))

    # 只对 GND 铺铜生成孔洞
    def _flat_points(flat_path):
        xs, ys = [], []
        i = 0
        while i < len(flat_path):
            v = flat_path[i]
            if isinstance(v, (int, float)):
                if i + 1 < len(flat_path) and isinstance(flat_path[i+1], (int, float)):
                    xs.append(float(v))
                    ys.append(float(flat_path[i+1]))
                    i += 2
                    continue
            i += 1
        return xs, ys

    # 外框 bbox (正确跳过 "L" 的方式)
    oxs, oys = _flat_points(pour_outer)
    ox_min, ox_max = min(oxs), max(oxs)
    oy_min, oy_max = min(oys), max(oys)

    gnd_holes = []
    for net, x_mm, y_mm, w_mm, h_mm, hole_mm in pcb_pads_mm:
        if net in ("GND", "MH"):
            continue  # 同网不开洞
        cx_mil = _mil(x_mm)
        cy_mil = _neg_y(y_mm)
        w_mil = _mil(w_mm)
        h_mil = _mil(h_mm)
        hole_diam = _mil(hole_mm) if hole_mm else 0
        clearance = GAP_MIL + 20  # ≈43mil
        hole_rect = _rect_from_center_mil(cx_mil, cy_mil, max(w_mil, hole_diam) + 40,
                                          max(h_mil, hole_diam) + 40, clearance)
        hxs, hys = _flat_points(hole_rect)
        if hxs and hys:
            hx_min, hx_max = min(hxs), max(hxs)
            hy_min, hy_max = min(hys), max(hys)
            if hx_min >= ox_min - 0.01 and hx_max <= ox_max + 0.01 and \
               hy_min >= oy_min - 0.01 and hy_max <= oy_max + 0.01:
                gnd_holes.append(hole_rect)

    gnd_complex_polygon = [pour_outer] + gnd_holes

    # --- GND pour on TOP (layerId=1) ---
    gnd_pour_id = _uuid()
    all_lines.append(_line("POUR", {"ticket": t(), "id": f'["POUR","{gnd_pour_id}"]'}, {
        "partitionId": "", "groupId": 0, "locked": False, "zIndex": 0.779,
        "netName": "GND", "layerId": LAYER["TOP"],
        "width": 1, "name": "TOP_GND", "order": 1,
        "path": gnd_complex_polygon,
        "pourType": ["SOLID", 2], "keepIsland": 1}))

    if native_poured and LAYER["TOP"] in native_poured:
        all_lines.append(_line("POURED", {"ticket": t(), "id": f'["POURED","poured_{gnd_pour_id}"]'}, {
            "partitionId": "", "targetId": gnd_pour_id,
            "strokeWidth": 0, "fill": 1,
            "path": native_poured[LAYER["TOP"]]}))

    # --- GND pour on BOTTOM (layerId=2) ---
    gnd_pour_bot_id = _uuid()
    all_lines.append(_line("POUR", {"ticket": t(), "id": f'["POUR","{gnd_pour_bot_id}"]'}, {
        "partitionId": "", "groupId": 0, "locked": False, "zIndex": 0.779,
        "netName": "GND", "layerId": LAYER["BOTTOM"],
        "width": 1, "name": "BOT_GND", "order": 2,
        "path": gnd_complex_polygon,
        "pourType": ["SOLID", 2], "keepIsland": 1}))

    if native_poured and LAYER["BOTTOM"] in native_poured:
        all_lines.append(_line("POURED", {"ticket": t(), "id": f'["POURED","poured_{gnd_pour_bot_id}"]'}, {
            "partitionId": "", "targetId": gnd_pour_bot_id,
            "strokeWidth": 0, "fill": 1,
            "path": native_poured[LAYER["BOTTOM"]]}))

    # --- Inner plane pour (4 层以上: GND plane on inner1, 独立 plane on inner2+) ---
    plane_layers = []
    if layers >= 4:
        plane_layers.append((15, "GND", "INNER1_GND"))
    if layers >= 6:
        plane_layers.append((16, "VIN", "INNER2_VIN"))

    for plane_lid, plane_net, plane_name in plane_layers:
        plane_pour_id = _uuid()
        all_lines.append(_line("POUR", {"ticket": t(), "id": f'["POUR","{plane_pour_id}"]'}, {
            "partitionId": "", "groupId": 0, "locked": False, "zIndex": 0.779,
            "netName": plane_net, "layerId": plane_lid,
            "width": 1, "name": plane_name, "order": 3,
            "path": [pour_outer],  # plane 不需要孔洞（铜皮覆盖整个内缩区域）
            "pourType": ["SOLID", 2], "keepIsland": 1}))
        if native_poured and plane_lid in native_poured:
            all_lines.append(_line("POURED", {"ticket": t(), "id": f'["POURED","poured_{plane_pour_id}"]'}, {
                "partitionId": "", "targetId": plane_pour_id,
                "strokeWidth": 0, "fill": 1,
                "path": native_poured[plane_lid]}))

    # --- 丝印层 STRING (TOP_SILK, layerId=3) ---
    silkscreen_strings = [
        # (text, x_mm, y_mm, layerId, fontSize, strokeWidth)
        (project_title, 4.0, 2.0, LAYER["TOP_SILK"], 40.0, 4.0),
        ("+" , 5.0, 17.5, LAYER["TOP_SILK"], 25.0, 3.0),  # J1 极性
        ("−" , 5.5, 19.0, LAYER["TOP_SILK"], 25.0, 3.0),  # J1 GND
        ("+" , 43.0, 17.5, LAYER["TOP_SILK"], 25.0, 3.0), # J2 极性
        ("−" , 43.5, 19.0, LAYER["TOP_SILK"], 25.0, 3.0), # J2 GND
    ]
    for text, x_mm, y_mm, lid, fsize, sw in silkscreen_strings:
        all_lines.append(_line("STRING", {"ticket": t(), "id": _uuid()}, {
            "partitionId": "", "groupId": 0, "locked": False, "zIndex": -1,
            "layerId": lid,
            "x": _mil(x_mm), "y": _neg_y(y_mm),
            "text": text, "fontFamily": "default",
            "fontSize": fsize, "strokeWidth": sw,
            "bold": False, "italic": False}))

    # ==================================================================
    # 打包成 .epro2 (外层 zip, 内部是 epro2 本身也是 zip!)
    # ==================================================================
    epru_text = "\n".join(all_lines) + "\n"

    inner_buf = io.BytesIO()
    with zipfile.ZipFile(inner_buf, "w", zipfile.ZIP_DEFLATED) as izf:
        izf.writestr("project2.json", json.dumps({
            "title": project_title,
            "cbb_project": False,
            "editorVersion": EDITOR_VERSION,
            "introduction": "",
            "description": f"CostPilot-AI {LDO_VERSION} LDO AMS1117-3.3 {layers}层",
            "tags": "[]",
        }, indent=2))
        izf.writestr(f"{epro2_name.replace('.epro2', '')}.epru", epru_text)
    inner_buf.seek(0)
    inner_bytes = inner_buf.read()

    # 写入 out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(inner_bytes)

    return out_path


def _json_has_type(ln: str, tname: str) -> bool:
    """Flexible match for JSON type field with optional spaces"""
    import re as _re
    return bool(_re.search(r'"type"\s*:\s*"' + tname + r'"', ln))

def _json_has_field(ln: str, fname: str, value: str = None) -> bool:
    import re as _re
    if value is None:
        return bool(_re.search(r'"' + fname + r'"\s*:', ln))
    # value can be string or number
    if isinstance(value, str):
        return bool(_re.search(r'"' + fname + r'"\s*:\s*"' + _re.escape(value) + r'"', ln))
    return bool(_re.search(r'"' + fname + r'"\s*:\s*' + str(value), ln))

def validate_ldo_epro2(epro2_path: Path, layers: int = 2, *,
                       model_bindings: Optional[Dict[str, str]] = None) -> dict:
    """
    静态校验: 铺铜外框→板框 gap ≥10mil + 孔洞在外框内 + POUR border 存在
    + 版本号 + 极性丝印 + COMPONENT 字段格式符合规范
    + PAD_NET 与共享网表一致 + 3D 绑定证据
    注意: 静态校验不等于原生 DRC；无原生 POURED/3D 时返回 CONDITIONAL。
    """
    import zipfile as _zf, io as _io, re as _re
    _re.compile("")  # ensure imported locally too

    result = {"status": "PASS", "errors": [], "warnings": []}

    if not epro2_path.exists():
        return {"status": "FAIL", "errors": [f"文件不存在: {epro2_path}"]}

    raw = epro2_path.read_bytes()
    try:
        inner = _zf.ZipFile(_io.BytesIO(raw))
    except Exception as e:
        return {"status": "FAIL", "errors": [f"无法解包 .epro2: {e}"]}

    all_text = b""
    for name in inner.namelist():
        all_text += inner.read(name)
    text = all_text.decode("utf-8", errors="ignore")
    lines = text.splitlines()

    # --- 版本号 ---
    # Check overall presence
    if "V1.0-r16" not in text:
        result["errors"].append("工程内版本号不含 V1.0-r16")
    # Ban ALL older versions (r13-r15) — r16 专属
    banned = ["V1.0-r13", "V1.0-r14", "V1.0-r15"]
    for bv in banned:
        if bv in text:
            result["errors"].append(f"工程内残留旧版本号 {bv}")
    # Also parse project2.json specifically — authoritative source
    for name in inner.namelist():
        if name.endswith("project2.json"):
            try:
                pj = json.loads(inner.read(name))
                pj_title = pj.get("title", "")
                pj_desc = pj.get("description", "")
                combined_pj = pj_title + pj_desc
                if "V1.0-r16" not in combined_pj:
                    result["errors"].append(
                        f"project2.json title/description 不含 V1.0-r16 "
                        f"(title={pj_title!r})")
                for bv in banned:
                    if bv in combined_pj:
                        result["errors"].append(
                            f"project2.json 含旧版本号 {bv}")
            except Exception:
                pass
            break

    # --- 极性丝印 (TOP_SILK layerId=3) — JSON 解析, 字段顺序无关 ---
    def _has_string(text_val: str, layer: int) -> bool:
        for ln in lines:
            if not _json_has_type(ln, "STRING"):
                continue
            if "||" not in ln:
                continue
            _, body = ln.split("||", 1)
            try:
                b = json.loads(body.rstrip("|"))
            except Exception:
                continue
            if b.get("layerId") == layer and b.get("text") == text_val:
                return True
        return False

    if not _has_string("+", 3):
        result["errors"].append("缺少极性丝印 '+' (TOP_SILK layerId=3)")
    if not _has_string("−", 3):
        result["errors"].append("缺少极性丝印 '−' (TOP_SILK layerId=3)")

    # --- 板框 POLY (layerId=11, polyType=NORMAL) ---
    board_path = None
    for ln in lines:
        if _json_has_type(ln, "POLY") and _json_has_field(ln, "layerId", 11):
            head, body = ln.split("||", 1)
            try:
                b = json.loads(body.rstrip("|"))
                if b.get("layerId") == 11:
                    board_path = b.get("path")
                    break
            except:
                pass

    def _flat_bbox(flat_path):
        """
        Parse .epru flat path format: [x1,y1,"L",x2,y2,x3,y3,x4,y4,x1,y1]
        Skip non-floats (the "L" separator), collect (float, float) pairs.
        """
        xs, ys = [], []
        i = 0
        while i < len(flat_path):
            v = flat_path[i]
            if isinstance(v, (int, float)):
                if i + 1 < len(flat_path) and isinstance(flat_path[i+1], (int, float)):
                    xs.append(float(v))
                    ys.append(float(flat_path[i+1]))
                    i += 2
                    continue
            i += 1
        if not xs:
            return 0.0, 0.0, 0.0, 0.0
        return min(xs), max(xs), min(ys), max(ys)

    pour_status = {"status": "BLOCKED", "reason": "未找到板框，无法校验铺铜"}
    if not board_path:
        result["errors"].append("未找到板框 POLY (layerId=11)")
    else:

        bx_min, bx_max, by_min, by_max = _flat_bbox(board_path)

        # --- POUR border (format spec: must precede POURED) ---
        pour_border_ids = {}  # uuid → path_data
        for ln in lines:
            if _json_has_type(ln, "POUR"):
                head, body = ln.split("||", 1)
                try:
                    h = json.loads(head)
                    b = json.loads(body.rstrip("|"))
                    hid = h.get("id", "")
                    pour_border_ids[hid] = b.get("path", [])
                except:
                    pass

        if not pour_border_ids:
            result["errors"].append("未找到 POUR border (格式规范要求 POUR + POURED 两步)")

        def _check_path_gaps(path_data, label):
            """Check a complex polygon path: outer→board gap + holes within outer"""
            if not path_data:
                return
            outer = path_data[0]
            holes = path_data[1:] if len(path_data) > 1 else []
            ox_min, ox_max, oy_min, oy_max = _flat_bbox(outer)

            gL = ox_min - bx_min
            gR = bx_max - ox_max
            gB = oy_min - by_min
            gT = by_max - oy_max
            min_gap = min(gL, gR, gB, gT)
            if min_gap < 10.0:
                result["errors"].append(
                    f"{label} 外框到板框最小净空 {min_gap:.2f}mil < 10mil")

            for hi, hpath in enumerate(holes):
                hx_min, hx_max, hy_min, hy_max = _flat_bbox(hpath)
                if (hx_min < ox_min - 0.01 or hx_max > ox_max + 0.01 or
                    hy_min < oy_min - 0.01 or hy_max > oy_max + 0.01):
                    result["errors"].append(f"{label} hole#{hi} 超出外框")

        # --- Check POUR border paths too (defense in depth) ---
        for hid, path_data in pour_border_ids.items():
            _check_path_gaps(path_data, f"POUR id={hid}")

        # --- POURED (铺铜填充结果) ---
        poured_count = 0
        poured_target_ids = set()
        for ln in lines:
            if _json_has_type(ln, "POURED"):
                poured_count += 1
                head, body = ln.split("||", 1)
                try:
                    b = json.loads(body.rstrip("|"))
                except:
                    continue

                target_id = b.get("targetId", "?")
                poured_target_ids.add(target_id)
                path_data = b.get("path", [])
                if not path_data:
                    result["errors"].append(f"POURED targetId={target_id} 无 path")
                    continue

                _check_path_gaps(path_data, f"POURED targetId={target_id}")

        if poured_count == 0:
            pour_status = {"status": "BLOCKED",
                           "reason": "POURED 只能由原生 rebuildCopperRegions 回读生成；静态生成器不再伪造"}
        else:
            pour_status = {"status": "STATIC_FILL_RECORDS_PRESENT_UNVERIFIED", "count": poured_count}
            # --- Every POUR border must have a matching POURED ---
            # POUR head id is like ["POUR","uuid"], we need the inner uuid
            for hid in pour_border_ids:
                try:
                    hjson = json.loads(hid)
                    pour_uuid = hjson[1] if len(hjson) > 1 else hid
                except:
                    pour_uuid = hid
                if pour_uuid not in poured_target_ids:
                    result["errors"].append(f"POUR border {pour_uuid} 无对应 POURED")

    # --- PAD_NET 必须与共享 LDO 网表逐脚一致 (GND/VOUT 根因检查) ---
    observed_padnets = set()
    for ln in lines:
        if not _json_has_type(ln, "PAD_NET"):
            continue
        head, body = ln.split("||", 1)
        try:
            hid = json.loads(head).get("id", "")
            b = json.loads(body.rstrip("|"))
        except Exception:
            continue
        m = _re.match(r"^pcb_(.+)_p([^_]+)$", hid)
        if m:
            observed_padnets.add((m.group(1), m.group(2), b.get("padNet")))
    expected_padnets = set(pad_net_records())
    if observed_padnets != expected_padnets:
        result["errors"].append(
            f"PAD_NET 与共享网表不一致: 缺 {sorted(expected_padnets - observed_padnets)} "
            f"多 {sorted(observed_padnets - expected_padnets)}")
    # GND 必须由铺铜连接，不允许静态手绘 GND 走线
    for ln in lines:
        if _json_has_type(ln, "LINE") and _json_has_field(ln, "netName", "GND"):
            result["errors"].append("GND 不应由手绘 LINE 走线连接；应由原生铺铜提供")
            break

    # --- 3D 模型绑定证据 (真实器件库查询结果，不接受占位 UUID) ---
    model_uuids = []
    for ln in lines:
        if not _json_has_type(ln, "META"):
            continue
        try:
            b = json.loads(ln.split("||", 1)[1].rstrip("|"))
        except Exception:
            continue
        for m in b.get("models") or []:
            if isinstance(m, dict) and m.get("uuid"):
                model_uuids.append(m["uuid"])
    refs = ("J1", "C1", "U1", "C2", "J2")
    if not model_bindings:
        three_d = {"status": "BLOCKED",
                   "reason": "未提供原生器件库 3D 模型绑定；不得伪造模型 UUID"}
    else:
        expected = [model_bindings[r] for r in refs if model_bindings.get(r)]
        invalid = [u for u in expected if len(u) not in (16, 32)
                   or any(c not in "0123456789abcdefABCDEF" for c in u)]
        missing = [u for u in expected if u not in model_uuids]
        three_d = {
            "status": "FAIL" if (invalid or missing or len(expected) != len(refs) or len(model_uuids) != len(expected)) else "STATIC_MATCH_ONLY",
            "model_count": len(model_uuids), "expected_count": len(refs),
            "invalid_uuids": invalid, "missing_uuids": missing,
        }

    result["three_d"] = three_d
    result["pour"] = pour_status
    blocking = ["NATIVE_POUR_REQUIRED", "3D_MODEL_UNVERIFIED"]
    # This builder writes placeholder SCH_PAGE components and no native wires.
    # Raw externally supplied UUIDs or fill paths do not prove native execution.
    blocking.append("NATIVE_SCHEMATIC_REQUIRED")
    result["scope"] = "STATIC_PCB_REFERENCE_ONLY_NOT_EDITABLE_SCHEMATIC"
    result["blocking_items"] = blocking
    result["status"] = "FAIL" if result["errors"] else ("CONDITIONAL" if blocking else "PASS")
    return result


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    import tempfile
    td = tempfile.mkdtemp()
    for l in [2, 4, 6]:
        out = Path(td) / f"ldo_{l}L.epro2"
        build_jlc_epro2(l, out)
        r = validate_ldo_epro2(out, l)
        print(f"{l}L: status={r['status']} errors={len(r['errors'])} "
              f"size={out.stat().st_size}")
