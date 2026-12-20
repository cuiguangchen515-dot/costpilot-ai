"""BOM 生成与导出。

只从已存在的真实设计产物（``schematic_plan.json``）读取器件，不调用 EDA，
不编造型号/立创编号。立创编号缺失时明确写 ``UNKNOWN``。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any

BOM_SCHEMA = "P0_BOM.v1"
BOM_CSV_FIELDS = [
    "designators",
    "quantity",
    "value",
    "device",
    "footprint",
    "lcsc_part",
    "lcsc_status",
    "device_uuid",
    "footprint_uuid",
]
_LCSC_RE = re.compile(r"^C\d+$")


def natural_key(text: str) -> list[Any]:
    """按字母 + 数字自然排序（R1 < R2 < R10）。"""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text)]


def plan_components(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """兼容 ``binding.plan`` 与扁平 plan 两种结构。"""
    if isinstance(plan.get("binding"), dict):
        inner = plan["binding"].get("plan") or {}
    else:
        inner = plan
    components = inner.get("components") or []
    return [item for item in components if isinstance(item, dict)]


def build_bom(plan: dict[str, Any], source_sha256: str | None = None) -> dict[str, Any]:
    components = plan_components(plan)
    if not components:
        raise ValueError("schematic plan contains no components")

    grouped: dict[tuple[str, ...], dict[str, Any]] = {}
    seen_refs: set[str] = set()
    for comp in components:
        refdes = str(comp.get("refdes") or comp.get("module_id") or "").strip()
        if not refdes:
            raise ValueError("component without refdes")
        if refdes in seen_refs:
            raise ValueError(f"duplicate BOM refdes: {refdes}")
        seen_refs.add(refdes)
        device = str(comp.get("symbol_name") or comp.get("device_key") or "").strip()
        footprint = str(comp.get("footprint_name") or "").strip()
        value = str(comp.get("value") or "").strip()
        supplier = str(comp.get("supplier_part") or "").strip()
        device_id = str(comp.get("device_uuid") or "").strip() or "UNKNOWN"
        footprint_id = str(comp.get("footprint_uuid") or "").strip() or "UNKNOWN"
        key = (device, value, footprint, supplier, device_id, footprint_id)
        row = grouped.get(key)
        if row is None:
            row = {
                "designators": [],
                "quantity": 0,
                "value": value or "UNKNOWN",
                "device": device or "UNKNOWN",
                "footprint": footprint or "UNKNOWN",
                "lcsc_part": supplier if supplier else "UNKNOWN",
                "lcsc_status": "PROVIDED" if _LCSC_RE.match(supplier) else "UNKNOWN",
                "device_uuid": str(comp.get("device_uuid") or "").strip() or "UNKNOWN",
                "footprint_uuid": str(comp.get("footprint_uuid") or "").strip() or "UNKNOWN",
            }
            grouped[key] = row
        row["designators"].append(refdes)
        row["quantity"] += 1

    rows = list(grouped.values())
    for row in rows:
        row["designators"].sort(key=natural_key)
        row["designator_text"] = " ".join(row["designators"])

    rows.sort(key=lambda row: natural_key(row["designators"][0]))
    return {
        "schema": BOM_SCHEMA,
        "source_plan_sha256": source_sha256,
        "fields": BOM_CSV_FIELDS,
        "rows": rows,
        "summary": {
            "line_count": len(rows),
            "component_count": sum(row["quantity"] for row in rows),
            "unknown_lcsc_lines": sum(1 for row in rows if row["lcsc_status"] == "UNKNOWN"),
        },
    }


def bom_csv_text(bom: dict[str, Any]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=BOM_CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in bom["rows"]:
        writer.writerow(
            {
                "designators": row["designator_text"],
                "quantity": row["quantity"],
                "value": row["value"],
                "device": row["device"],
                "footprint": row["footprint"],
                "lcsc_part": row["lcsc_part"],
                "lcsc_status": row["lcsc_status"],
                "device_uuid": row["device_uuid"],
                "footprint_uuid": row["footprint_uuid"],
            }
        )
    return buffer.getvalue()


def write_bom_exports(
    design_dir: Path, plan: dict[str, Any], source_path: Path | None = None
) -> dict[str, Any]:
    source_sha = None
    if source_path and source_path.exists():
        source_sha = hashlib.sha256(source_path.read_bytes()).hexdigest()
    bom = build_bom(plan, source_sha256=source_sha)
    out_dir = design_dir / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "bom.csv"
    json_path = out_dir / "bom.json"
    # utf-8-sig 让 Excel 直接打开中文/特殊字符不乱码。
    csv_path.write_text(bom_csv_text(bom), encoding="utf-8-sig", newline="")
    json_path.write_text(json.dumps(bom, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "bom": bom,
        "files": [str(csv_path), str(json_path)],
        "csv_path": csv_path,
        "json_path": json_path,
    }


__all__ = [
    "BOM_SCHEMA",
    "BOM_CSV_FIELDS",
    "build_bom",
    "bom_csv_text",
    "write_bom_exports",
    "plan_components",
    "natural_key",
]
