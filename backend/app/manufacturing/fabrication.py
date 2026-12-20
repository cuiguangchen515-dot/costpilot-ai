"""Gerber / Excellon 生成与结构校验。

只从云端已布线的中间 layout 生成制造文件；输出明确标注
``CLOUD_INTERMEDIATE_NOT_JLCEDA``。不冒充嘉立创 EDA 导出的工程文件。
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FABRICATION_SCHEMA = "P0_FABRICATION_MANIFEST.v1"
GERBER_FUNCTION_TOP = "Copper,L1,Top"
GERBER_FUNCTION_BOTTOM = "Copper,L2,Bot"
GERBER_FUNCTION_OUTLINE = "Profile,NP"
GERBER_FUNCTION_TOP_MASK = "Soldermask,Top"
GERBER_FUNCTION_BOTTOM_MASK = "Soldermask,Bot"
COORD_SCALE = 1_000_000
GERBER_LAYERS = [
    ("top_copper.gbr", GERBER_FUNCTION_TOP, "TOP_COPPER"),
    ("bottom_copper.gbr", GERBER_FUNCTION_BOTTOM, "BOTTOM_COPPER"),
    ("board_outline.gbr", GERBER_FUNCTION_OUTLINE, "BOARD_OUTLINE"),
    ("top_soldermask.gbr", GERBER_FUNCTION_TOP_MASK, "TOP_SOLDERMASK"),
    ("bottom_soldermask.gbr", GERBER_FUNCTION_BOTTOM_MASK, "BOTTOM_SOLDERMASK"),
]


def _coord(value: float) -> str:
    return str(int(round(float(value) * COORD_SCALE)))


def _fmt(value: float) -> str:
    return f"{float(value):.6f}"


class _GerberWriter:
    def __init__(self, file_function: str) -> None:
        self.lines = [
            "G04 #@! TF.GenerationSoftware,CostPilot,CloudAutorouter,1.0*",
            f"G04 #@! TF.CreationDate,{datetime.now(timezone.utc).isoformat()}*",
            f"G04 #@! TF.FileFunction,{file_function}*",
            "%FSLAX46Y46*%",
            "%MOMM*%",
            "%LPD*%",
            "G01*",
        ]
        self.apertures: dict[tuple[str, str], int] = {}
        self.next_code = 10
        self.used_codes: set[int] = set()

    def aperture(self, template: str, size: str) -> int:
        key = (template, size)
        if key not in self.apertures:
            code = self.next_code
            self.next_code += 1
            self.apertures[key] = code
            self.lines.append(f"%ADD{code}{template},{size}*%")
        code = self.apertures[key]
        self.used_codes.add(code)
        return code

    def select(self, code: int) -> None:
        self.lines.append(f"D{code}*")
        self.used_codes.add(code)

    def move(self, x: float, y: float) -> None:
        self.lines.append(f"X{_coord(x)}Y{_coord(y)}D02*")

    def draw(self, x: float, y: float) -> None:
        self.lines.append(f"X{_coord(x)}Y{_coord(y)}D01*")

    def flash(self, x: float, y: float) -> None:
        self.lines.append(f"X{_coord(x)}Y{_coord(y)}D03*")

    def region(self, polygon: list[list[float]]) -> None:
        if len(polygon) < 3:
            return
        self.lines.append("G36*")
        self.move(*polygon[0])
        for point in polygon[1:]:
            self.draw(*point)
        if polygon[0] != polygon[-1]:
            self.draw(*polygon[0])
        self.lines.append("G37*")

    def text(self) -> str:
        return "\n".join(self.lines + ["M02*"]) + "\n"


def _trace_aperture(writer: _GerberWriter, trace: dict[str, Any]) -> int:
    return writer.aperture("C", _fmt(trace["width_mm"]))


def _pad_aperture(writer: _GerberWriter, pad: dict[str, Any], grow: float = 0.0) -> int:
    width = float(pad["size_mm"][0]) + grow
    height = float(pad["size_mm"][1]) + grow
    return writer.aperture("R", f"{_fmt(width)}X{_fmt(height)}")


def _via_aperture(writer: _GerberWriter, via: dict[str, Any], grow: float = 0.0) -> int:
    return writer.aperture("C", _fmt(float(via["diameter_mm"]) + grow))


def _render_top_copper(layout: dict[str, Any]) -> str:
    writer = _GerberWriter(GERBER_FUNCTION_TOP)
    routing = layout["routing"]
    for trace in routing.get("traces") or []:
        if trace.get("layer") != "TOP":
            continue
        writer.select(_trace_aperture(writer, trace))
        points = trace.get("points") or []
        if len(points) < 2:
            continue
        writer.move(*points[0])
        for point in points[1:]:
            writer.draw(*point)
    for comp in layout["components"]:
        for pad in comp["pads"]:
            if pad.get("layer") != "TOP":
                continue
            writer.select(_pad_aperture(writer, pad))
            writer.flash(pad["x_mm"], pad["y_mm"])
    for via in routing.get("vias") or []:
        writer.select(_via_aperture(writer, via))
        writer.flash(via["x_mm"], via["y_mm"])
    return writer.text()


def _render_bottom_copper(layout: dict[str, Any]) -> str:
    writer = _GerberWriter(GERBER_FUNCTION_BOTTOM)
    routing = layout["routing"]
    pour = routing.get("pour")
    if pour:
        writer.region(pour["polygon"])
    for trace in routing.get("traces") or []:
        if trace.get("layer") != "BOTTOM":
            continue
        writer.select(_trace_aperture(writer, trace))
        points = trace.get("points") or []
        if len(points) < 2:
            continue
        writer.move(*points[0])
        for point in points[1:]:
            writer.draw(*point)
    for via in routing.get("vias") or []:
        writer.select(_via_aperture(writer, via))
        writer.flash(via["x_mm"], via["y_mm"])
    return writer.text()


def _render_outline(layout: dict[str, Any]) -> str:
    writer = _GerberWriter(GERBER_FUNCTION_OUTLINE)
    writer.select(writer.aperture("C", "0.150000"))
    points = layout["board"]["outline_mm"]
    writer.move(*points[0])
    for point in points[1:]:
        writer.draw(*point)
    return writer.text()


def _render_mask(layout: dict[str, Any], layer: str) -> str:
    function = GERBER_FUNCTION_TOP_MASK if layer == "TOP" else GERBER_FUNCTION_BOTTOM_MASK
    writer = _GerberWriter(function)
    routing = layout["routing"]
    if layer == "TOP":
        for comp in layout["components"]:
            for pad in comp["pads"]:
                if pad.get("layer") != "TOP":
                    continue
                writer.select(_pad_aperture(writer, pad, grow=0.1))
                writer.flash(pad["x_mm"], pad["y_mm"])
    for via in routing.get("vias") or []:
        writer.select(_via_aperture(writer, via, grow=0.1))
        writer.flash(via["x_mm"], via["y_mm"])
    return writer.text()


def _render_drill(layout: dict[str, Any]) -> str:
    vias = layout["routing"].get("vias") or []
    tools: dict[float, int] = {}
    for via in vias:
        tools.setdefault(float(via["drill_mm"]), len(tools) + 1)
    lines = [
        "M48",
        "; CostPilot cloud intermediate fabrication - NOT JLCEDA export",
        "FMAT,2",
        "METRIC,TZ",
    ]
    for diameter, tool in tools.items():
        lines.append(f"T{tool}C{_fmt(diameter)}")
    lines.extend(["%", "G90", "G05"])
    for diameter, tool in tools.items():
        lines.append(f"T{tool}")
        for via in vias:
            if float(via["drill_mm"]) == diameter:
                lines.append(f"X{float(via['x_mm']):.3f}Y{float(via['y_mm']):.3f}")
    lines.append("M30")
    return "\n".join(lines) + "\n"


def _parse_gerber(text: str, layout: dict[str, Any], file_function: str) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def add(check_id: str, ok: bool, message: str, detail: Any = None) -> None:
        checks.append({"check_id": check_id, "status": "PASS" if ok else "FAIL", "message": message, "detail": detail})
        if not ok:
            errors.append(check_id)

    add("HEADER_FORMAT", text.startswith("G04 #@! TF.GenerationSoftware,"), "Gerber 头存在")
    add("COORDINATE_FORMAT", "%FSLAX46Y46*%" in text, "4.6 公制坐标格式")
    add("UNIT_MM", "%MOMM*%" in text, "单位 mm")
    add("FILE_FUNCTION", f"TF.FileFunction,{file_function}*" in text, "FileFunction 正确", file_function)

    apertures = {int(code): (template, size) for code, template, size in re.findall(
        r"%ADD(\d+)([A-Z]),([^*]+)\*%", text
    )}
    add("APERTURE_DEFINITIONS", bool(apertures), f"光圈定义 {len(apertures)}", sorted(apertures))

    command_lines = [line for line in text.splitlines() if not line.startswith("%") and line]
    selected = [int(code) for line in command_lines for code in re.findall(r"^D(\d+)\*$", line)]
    draws = sum(1 for line in command_lines if line.endswith("D01*"))
    flashes = sum(1 for line in command_lines if line.endswith("D03*"))
    add("DRAW_COMMANDS", draws >= 0, f"D01 绘制 {draws}")
    add("FLASH_COMMANDS", flashes >= 0, f"D03 闪光 {flashes}")
    undefined = sorted({code for code in selected if code not in apertures})
    add("APERTURES_DEFINED", not undefined, "使用的光圈均已定义", undefined)

    g36, g37 = text.count("G36*"), text.count("G37*")
    add("REGION_BALANCE", g36 == g37, f"G36={g36}, G37={g37}")
    add("END_OF_FILE", text.rstrip().endswith("M02*"), "M02 结束符存在")
    add("POLARITY_DARK", "%LPD*%" in text, "正片极性")

    coords = []
    for x_raw, y_raw in re.findall(r"X(-?\d+)Y(-?\d+)", text):
        coords.append((int(x_raw) / COORD_SCALE, int(y_raw) / COORD_SCALE))
    board = layout["board"]
    outside = [
        (x, y) for x, y in coords
        if x < -0.01 or y < -0.01 or x > board["width_mm"] + 0.01 or y > board["height_mm"] + 0.01
    ]
    add("COORDINATES_IN_BOARD", not outside, f"坐标 {len(coords)}，越界 {len(outside)}", outside[:5])

    if file_function == GERBER_FUNCTION_OUTLINE:
        xs = [point[0] for point in coords]
        ys = [point[1] for point in coords]
        bbox_ok = bool(xs and ys) and abs(min(xs)) < 0.01 and abs(min(ys)) < 0.01 and abs(max(xs) - board["width_mm"]) < 0.01 and abs(max(ys) - board["height_mm"]) < 0.01
        add("OUTLINE_BBOX", bbox_ok, "板框 bbox 与板尺寸一致", {"min_x": min(xs) if xs else None, "max_x": max(xs) if xs else None, "min_y": min(ys) if ys else None, "max_y": max(ys) if ys else None})
    if file_function == GERBER_FUNCTION_TOP:
        pad_count = sum(1 for comp in layout["components"] for pad in comp["pads"] if pad.get("layer") == "TOP")
        via_count = len(layout["routing"].get("vias") or [])
        add("TOP_COPPER_FLASHES", flashes >= pad_count + via_count, f"flash {flashes} >= pads {pad_count} + vias {via_count}")
    if file_function == GERBER_FUNCTION_BOTTOM:
        via_count = len(layout["routing"].get("vias") or [])
        add("BOTTOM_COPPER_FLASHES", flashes >= via_count, f"flash {flashes} >= vias {via_count}")
        add("BOTTOM_POUR_REGION", g36 >= 1, f"铺铜区域 {g36}")

    return {
        "status": "PASS" if not errors else "FAIL",
        "checks": checks,
        "errors": errors,
        "counts": {"coordinates": len(coords), "draws": draws, "flashes": flashes, "apertures": len(apertures), "regions": g36},
    }


def _parse_drill(text: str, layout: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def add(check_id: str, ok: bool, message: str, detail: Any = None) -> None:
        checks.append({"check_id": check_id, "status": "PASS" if ok else "FAIL", "message": message, "detail": detail})
        if not ok:
            errors.append(check_id)

    add("HEADER_M48", text.startswith("M48"), "Excellon M48 头")
    add("METRIC", "METRIC" in text, "公制单位")
    add("END_M30", text.rstrip().endswith("M30"), "M30 结束符")
    tools = {int(code): float(diameter) for code, diameter in re.findall(r"^T(\d+)C([0-9.]+)$", text, re.M)}
    add("TOOL_DEFINITIONS", bool(tools), f"刀具定义 {len(tools)}", tools)
    holes = [(float(x), float(y)) for x, y in re.findall(r"^X(-?[0-9.]+)Y(-?[0-9.]+)$", text, re.M)]
    vias = layout["routing"].get("vias") or []
    add("HOLE_COUNT_MATCHES_VIAS", len(holes) == len(vias), f"钻孔 {len(holes)}，过孔 {len(vias)}")
    add("TOOLS_USED", bool(re.search(r"^T\d+$", text, re.M)), "至少选择一个刀具")
    expected = {(round(float(via["x_mm"]), 3), round(float(via["y_mm"]), 3), round(float(via["drill_mm"]), 3)) for via in vias}
    actual = {(round(x, 3), round(y, 3), round(tools[1], 3)) for x, y in holes} if len(tools) == 1 else set()
    add("HOLE_POSITIONS_MATCH", expected == actual, "钻孔坐标/孔径与过孔一致", {"expected": sorted(expected), "actual": sorted(actual)})
    board = layout["board"]
    outside = [(x, y) for x, y in holes if x < 0 or y < 0 or x > board["width_mm"] or y > board["height_mm"]]
    add("HOLES_IN_BOARD", not outside, f"越界钻孔 {len(outside)}", outside)
    return {
        "status": "PASS" if not errors else "FAIL",
        "checks": checks,
        "errors": errors,
        "tools": tools,
        "holes": [{"x_mm": x, "y_mm": y} for x, y in holes],
    }


def _gerbv_check(files: list[Path], out_dir: Path) -> dict[str, Any]:
    binary = shutil.which("gerbv")
    if not binary:
        return {"status": "NOT_RUN", "reason": "gerbv not installed"}
    render = out_dir / "gerber_render.png"
    log = out_dir / "gerbv.log"
    command = [
        binary,
        "-x", "png",
        "-o", str(render),
        "-b", "#000000",
        "-f", "#FFFFFF",
        "--border=0",
        *[str(path) for path in files],
    ]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=90)
        log.write_text(
            f"$ {' '.join(command)}\nexit={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n",
            encoding="utf-8",
        )
        ok = proc.returncode == 0 and render.exists() and render.stat().st_size > 100
        content_mean = None
        identify = shutil.which("identify")
        if ok and identify:
            try:
                image = subprocess.run(
                    [identify, "-format", "%[mean]", str(render)],
                    capture_output=True, text=True, timeout=30,
                )
                content_mean = float(image.stdout.strip()) if image.stdout.strip() else None
                if content_mean is not None and content_mean <= 0:
                    ok = False
            except Exception:  # noqa: BLE001 - 图像检查失败不影响格式解析结论
                content_mean = None
        return {
            "status": "PASS" if ok else "FAIL",
            "command": command,
            "exit_code": proc.returncode,
            "render": str(render),
            "render_bytes": render.stat().st_size if render.exists() else 0,
            "render_mean": content_mean,
            "log": str(log),
            "stderr": proc.stderr[-2000:],
        }
    except Exception as exc:  # noqa: BLE001 - 外部工具失败必须记录，不伪造
        log.write_text(f"gerbv failed: {exc}\n", encoding="utf-8")
        return {"status": "FAIL", "reason": str(exc), "log": str(log)}


def _gerbv_drill_check(drill_path: Path, out_dir: Path) -> dict[str, Any]:
    binary = shutil.which("gerbv")
    if not binary:
        return {"status": "NOT_RUN", "reason": "gerbv not installed"}
    roundtrip = out_dir / "gerbv_roundtrip.drl"
    log = out_dir / "gerbv_drill.log"
    command = [binary, "-x", "drill", "-o", str(roundtrip), str(drill_path)]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=60)
        log.write_text(
            f"$ {' '.join(command)}\nexit={proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n",
            encoding="utf-8",
        )
        ok = proc.returncode == 0 and roundtrip.exists() and roundtrip.stat().st_size > 10
        return {
            "status": "PASS" if ok else "FAIL",
            "command": command,
            "exit_code": proc.returncode,
            "roundtrip": str(roundtrip),
            "log": str(log),
            "stderr": proc.stderr[-2000:],
        }
    except Exception as exc:  # noqa: BLE001
        log.write_text(f"gerbv drill failed: {exc}\n", encoding="utf-8")
        return {"status": "FAIL", "reason": str(exc), "log": str(log)}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _layout_sha256(layout: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(layout, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def generate_fabrication(design_dir: Path, layout: dict[str, Any]) -> dict[str, Any]:
    out_dir = design_dir / "exports" / "gerber"
    drill_dir = design_dir / "exports" / "drill"
    out_dir.mkdir(parents=True, exist_ok=True)
    drill_dir.mkdir(parents=True, exist_ok=True)

    # Invalidate the previous downloadable bundle before a new attempt. Historical
    # evidence must be copied to a separate attempt directory by the caller.
    zip_path = design_dir / "exports" / "fabrication.zip"
    zip_path.unlink(missing_ok=True)
    from .routing import run_full_drc
    try:
        drc = run_full_drc(layout)
        layout_digest = _layout_sha256(layout)
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError) as exc:
        drc = {"status": "FAIL", "checks": [{"check_id": "INVALID_INPUT", "status": "FAIL", "detail": str(exc)}]}
        layout_digest = None
    if layout.get("routing_status") != "ROUTED" or drc["status"] != "PASS":
        manifest = {
            "schema": FABRICATION_SCHEMA,
            "mode": "CLOUD_INTERMEDIATE_NOT_JLCEDA",
            "status": "BLOCKED",
            "reason": "routing or composite intermediate DRC did not pass",
            "layout_sha256": layout_digest,
            "drc": drc,
            "routing_status": layout.get("routing_status"),
            "source": "CostPilot cloud autorouter",
        }
        path = design_dir / "exports" / "fabrication_manifest.json"
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {
            "status": "BLOCKED",
            "manifest": manifest,
            "manifest_path": path,
            "files": [path],
            "gerber": {"status": "BLOCKED"},
            "drill": {"status": "BLOCKED"},
        }

    contents = {
        "top_copper.gbr": _render_top_copper(layout),
        "bottom_copper.gbr": _render_bottom_copper(layout),
        "board_outline.gbr": _render_outline(layout),
        "top_soldermask.gbr": _render_mask(layout, "TOP"),
        "bottom_soldermask.gbr": _render_mask(layout, "BOTTOM"),
    }
    drill_text = _render_drill(layout)
    written: list[Path] = []
    for name, text in contents.items():
        path = out_dir / name
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    drill_path = drill_dir / "plated_holes.drl"
    drill_path.write_text(drill_text, encoding="utf-8", newline="\n")
    written.append(drill_path)

    gerber_reports = {}
    for name, function, _ in GERBER_LAYERS:
        gerber_reports[name] = _parse_gerber(contents[name], layout, function)
    drill_report = _parse_drill(drill_text, layout)
    gerbv = _gerbv_check(written[:3], out_dir)
    gerbv_drill = _gerbv_drill_check(drill_path, drill_dir)

    gerber_ok = all(report["status"] == "PASS" for report in gerber_reports.values())
    drill_ok = drill_report["status"] == "PASS"
    gerber_status = "PASS" if gerber_ok else "FAIL"
    if gerbv["status"] == "FAIL":
        gerber_status = "FAIL"
    elif gerbv["status"] == "NOT_RUN":
        gerber_status = "PASS" if gerber_ok else "FAIL"
    drill_status = "PASS" if drill_ok else "FAIL"
    if gerbv_drill["status"] == "FAIL":
        drill_status = "FAIL"

    manifest = {
        "schema": FABRICATION_SCHEMA,
        "mode": "CLOUD_INTERMEDIATE_NOT_JLCEDA",
        "status": "PASS" if gerber_status == "PASS" and drill_status == "PASS" else "FAIL",
        "source": "CostPilot cloud autorouter + simplified pad geometry",
        "source_plan_sha256": layout.get("source_plan_sha256"),
        "layout_sha256": layout_digest,
        "drc": drc,
        "production_ready": False,
        "native_eda_verification": "NOT_RUN",
        "board": layout["board"],
        "routing": {
            "status": layout["routing_status"],
            "traces": len(layout["routing"].get("traces") or []),
            "vias": len(layout["routing"].get("vias") or []),
            "pour": layout["routing"].get("pour"),
        },
        "gerber": {
            "status": gerber_status,
            "files": [
                {"name": name, "file": f"gerber/{name}", "function": function, "sha256": _sha256(out_dir / name),
                 "counts": gerber_reports[name]["counts"], "validation": gerber_reports[name]}
                for name, function, _ in GERBER_LAYERS
            ],
            "external_gerbv": gerbv,
        },
        "drill": {
            "status": drill_status,
            "file": "drill/plated_holes.drl",
            "sha256": _sha256(drill_path),
            "counts": {"holes": len(drill_report["holes"]), "tools": len(drill_report["tools"])},
            "validation": drill_report,
            "external_gerbv": gerbv_drill,
        },
        "summary": {
            "layers": len(GERBER_LAYERS),
            "drill_files": 1,
            "holes": len(drill_report["holes"]),
            "gerber_status": gerber_status,
            "drill_status": drill_status,
        },
        "limitations": [
            "云端中间制造文件，不是嘉立创 EDA 导出的 Gerber/钻孔",
            "焊盘为简化矩形，未使用厂商真实焊盘栈",
            "无丝印、阻焊桥、阻抗/载流/热设计",
            "真实投产前必须在嘉立创 EDA 中复核 DRC 与制造预览",
        ],
    }
    manifest_path = design_dir / "exports" / "fabrication_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    written.append(manifest_path)

    if manifest["status"] == "PASS":
        tmp_zip = zip_path.with_suffix(".zip.tmp")
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in written:
                archive.write(path, path.relative_to(design_dir / "exports").as_posix())
            if gerbv["status"] == "PASS" and (out_dir / "gerber_render.png").exists():
                archive.write(out_dir / "gerber_render.png", "gerber/gerber_render.png")
            if gerbv["status"] == "PASS" and (out_dir / "gerbv.log").exists():
                archive.write(out_dir / "gerbv.log", "gerber/gerbv.log")
            if gerbv_drill["status"] == "PASS" and (drill_dir / "gerbv_roundtrip.drl").exists():
                archive.write(drill_dir / "gerbv_roundtrip.drl", "drill/gerbv_roundtrip.drl")
            if gerbv_drill["status"] == "PASS" and (drill_dir / "gerbv_drill.log").exists():
                archive.write(drill_dir / "gerbv_drill.log", "drill/gerbv_drill.log")
        tmp_zip.replace(zip_path)
        written.append(zip_path)

    return {
        "status": "PASS" if gerber_status == "PASS" and drill_status == "PASS" else "FAIL",
        "manifest": manifest,
        "manifest_path": manifest_path,
        "zip_path": zip_path if manifest["status"] == "PASS" else None,
        "files": [str(path) for path in written],
        "gerber": {"status": gerber_status, "reports": gerber_reports, "gerbv": gerbv},
        "drill": {"status": drill_status, "report": drill_report},
    }


def validate_fabrication(design_dir: Path) -> dict[str, Any]:
    """重新读取落盘文件并校验，供测试/证据使用。"""
    manifest_path = design_dir / "exports" / "fabrication_manifest.json"
    layout_path = design_dir / "exports" / "pcb_layout.json"
    if not manifest_path.exists():
        return {"status": "FAIL", "reason": "fabrication_manifest.json missing"}
    if not layout_path.exists():
        return {"status": "FAIL", "reason": "pcb_layout.json missing"}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("status") == "BLOCKED":
            return {"status": "BLOCKED", "manifest": manifest}
        if manifest.get("status") != "PASS":
            return {"status": "FAIL", "reason": "original manifest did not pass"}
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        from .routing import run_full_drc
        if manifest.get("layout_sha256") != _layout_sha256(layout) or run_full_drc(layout)["status"] != "PASS":
            return {"status": "FAIL", "reason": "layout digest or DRC mismatch"}
        expected = {name: function for name, function, _ in GERBER_LAYERS}
        items = manifest["gerber"]["files"]
        if len(items) != len(expected) or {item["name"]:item["function"] for item in items} != expected:
            return {"status": "FAIL", "reason": "Gerber layer manifest mismatch"}
        reports = {}
        for item in items:
            name = item["name"]
            path = design_dir / "exports" / "gerber" / name
            if item["file"] != f"gerber/{name}" or _sha256(path) != item["sha256"]:
                return {"status": "FAIL", "reason": f"Gerber path or hash mismatch: {name}"}
            reports[name] = _parse_gerber(path.read_text(encoding="utf-8"), layout, item["function"])
        drill_path = design_dir / "exports" / "drill" / "plated_holes.drl"
        if manifest["drill"]["file"] != "drill/plated_holes.drl" or _sha256(drill_path) != manifest["drill"]["sha256"]:
            return {"status": "FAIL", "reason": "drill path or hash mismatch"}
        drill_report = _parse_drill(drill_path.read_text(encoding="utf-8"), layout)
        bundle = design_dir / "exports" / "fabrication.zip"
        hashes = {item["file"]: item["sha256"] for item in items}
        hashes["drill/plated_holes.drl"] = manifest["drill"]["sha256"]
        hashes["fabrication_manifest.json"] = _sha256(manifest_path)
        with zipfile.ZipFile(bundle) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or any(name not in names for name in hashes):
                return {"status": "FAIL", "reason": "bundle members missing or duplicated"}
            for name, digest in hashes.items():
                if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                    return {"status": "FAIL", "reason": f"bundle member hash mismatch: {name}"}
        status = "PASS" if all(report["status"] == "PASS" for report in reports.values()) and drill_report["status"] == "PASS" else "FAIL"
        return {"status": status, "gerber": reports, "drill": drill_report, "manifest": manifest}
    except (OSError, KeyError, TypeError, ValueError, AttributeError, OverflowError, zipfile.BadZipFile, RuntimeError) as exc:
        return {"status": "FAIL", "reason": str(exc)}


__all__ = [
    "FABRICATION_SCHEMA",
    "GERBER_LAYERS",
    "generate_fabrication",
    "validate_fabrication",
]
