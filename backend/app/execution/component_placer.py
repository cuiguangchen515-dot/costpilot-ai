"""component_placer：真实库器件绑定、放置与快照。

约束：
  - 器件身份以 device UUID + 库内规范名称为核心（R7）；
  - 不通过 properties 覆盖 Symbol/Footprint/Device（R6）；
  - 引脚坐标只能来自 EDA 实际返回，不能自行推算；
  - 放置结果必须逐项核对 device/symbol/footprint/料号/坐标/旋转。
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .cli import (
    TEMPLATES,
    ExecutionModuleError,
    InvalidInputError,
    ValidationFailedError,
    render_template,
)
from .project_manager import ProjectRef

_REQUIRED = ("refdes", "device_uuid", "library_uuid", "library_name", "value")
_EPS = 1e-6


@dataclass(frozen=True)
class ComponentSpec:
    refdes: str
    device_uuid: str
    library_uuid: str
    library_name: str
    value: str
    x: float
    y: float
    rotation: int = 0
    mirror: bool = False
    symbol_uuid: str = ""
    footprint_uuid: str = ""
    supplier_part: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ComponentSpec":
        missing = [k for k in _REQUIRED if not str(data.get(k) or "").strip()]
        if missing:
            raise InvalidInputError("component spec is missing required fields", {"missing": missing, "spec": data})
        try:
            x = float(data["x"])
            y = float(data["y"])
            rotation = int(data.get("rotation", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidInputError("component spec has invalid x/y/rotation", {"spec": data}) from exc
        if not math.isfinite(x) or not math.isfinite(y):
            raise InvalidInputError("component coordinates must be finite", {"spec": data})
        return cls(
            refdes=str(data["refdes"]),
            device_uuid=str(data["device_uuid"]),
            library_uuid=str(data["library_uuid"]),
            library_name=str(data["library_name"]),
            value=str(data["value"]),
            x=x,
            y=y,
            rotation=rotation,
            mirror=bool(data.get("mirror", False)),
            symbol_uuid=str(data.get("symbol_uuid") or ""),
            footprint_uuid=str(data.get("footprint_uuid") or ""),
            supplier_part=str(data.get("supplier_part") or ""),
            metadata=dict(data.get("metadata") or {}),
        )

    def to_js(self) -> dict[str, Any]:
        return asdict(self)


def _validate_specs(specs: list[ComponentSpec]) -> None:
    if not specs:
        raise InvalidInputError("at least one component spec is required")
    refdes = [s.refdes for s in specs]
    if len(set(refdes)) != len(refdes):
        raise InvalidInputError("component refdes values must be unique", {"refdes": refdes})
    if not all(s.library_uuid == specs[0].library_uuid for s in specs):
        raise InvalidInputError("all components in one placement run must use the same libraryUuid")


def resolve_device(
    cli: Any,
    session_id: str,
    device_uuid: str,
    library_uuid: str,
    *,
    workdir: Path,
    log_prefix: str = "device",
) -> dict[str, Any]:
    """只读读取真实库器件绑定，用于放置前身份校验。"""
    if not device_uuid or not library_uuid:
        raise InvalidInputError("device_uuid and library_uuid are required")
    if not session_id:
        raise InvalidInputError("session_id is required for device lookup")
    js = render_template(
        TEMPLATES / "read_device.js",
        Path(workdir) / f"{log_prefix}_read_device.js",
        {"__DEVICE_UUID__": device_uuid, "__LIBRARY_UUID__": library_uuid},
    )
    result = cli.invoke(session_id, js, log_name=f"{log_prefix}_read_device")
    if not isinstance(result, dict) or not result.get("ok"):
        raise ExecutionModuleError("library device lookup failed", {"deviceUuid": device_uuid, "result": result})
    return result


def place_all(
    cli: Any,
    project: ProjectRef,
    specs: list[ComponentSpec],
    *,
    workdir: Path,
    log_prefix: str = "place",
) -> dict[str, Any]:
    """按规格放置全部器件，并验证真实返回的身份与几何。"""
    if not project.schematic_name or not project.page_name:
        raise InvalidInputError("project must have a resolved schematic/page before placement")
    _validate_specs(specs)
    payload = [s.to_js() for s in specs]
    js = render_template(
        TEMPLATES / "place_components.js",
        Path(workdir) / f"{log_prefix}_place_components.js",
        {
            "__LIBRARY_UUID__": specs[0].library_uuid,
            "__SPECS_JSON__": __import__("json").dumps(payload, ensure_ascii=False),
            "__PROJECT_ID__": project.project_id,
            "__SCHEMATIC_NAME__": project.schematic_name,
            "__PAGE_NAME__": project.page_name,
        },
    )
    result = cli.invoke(project.session_id, js, log_name=f"{log_prefix}_place_components")
    if not isinstance(result, dict):
        raise ExecutionModuleError("placement probe returned a non-object", {"result": result})
    components = result.get("components") or []
    if len(components) != len(specs):
        raise ExecutionModuleError(
            "EDA did not place all requested components",
            {"expected": len(specs), "actual": len(components), "error": result.get("error")},
        )

    by_refdes: dict[str, dict[str, Any]] = {}
    problems: list[dict[str, Any]] = []
    for spec, rec in zip(specs, components):
        if rec.get("refdes") != spec.refdes:
            raise ExecutionModuleError(
                "placement response order/refdes mismatch", {"expected": spec.refdes, "actual": rec.get("refdes")}
            )
        if rec.get("error") or not rec.get("detail") or not (rec.get("pins") or []):
            raise ExecutionModuleError(
                "component was not placed or pins were not readable",
                {"refdes": spec.refdes, "error": rec.get("error")},
            )
        verify = rec.get("verification") or {}
        detail = rec.get("detail") or {}
        checks = {
            "supplierPartMatches": verify.get("supplierPartMatches") is True,
            "symbolMatches": verify.get("symbolMatches") is True,
            "footprintMatches": verify.get("footprintMatches") is True,
            "libraryDeviceMatches": verify.get("libraryDeviceMatches") is True,
            "designator": detail.get("designator") == spec.refdes,
            "x": _close(detail.get("x"), spec.x),
            "y": _close(detail.get("y"), spec.y),
            "rotation": int(detail.get("rotation") or 0) == spec.rotation,
            "mirror": bool(detail.get("mirror")) == spec.mirror,
        }
        failed = [k for k, ok in checks.items() if not ok]
        if failed:
            problems.append({"refdes": spec.refdes, "failed": failed, "verification": verify})
        by_refdes[spec.refdes] = rec

    if problems:
        raise ValidationFailedError(
            "placed component identity or geometry does not match the specification",
            {"problems": problems},
        )
    return {
        "schema": "PlacementResult.v1",
        "components": components,
        "byRefdes": by_refdes,
        "refdesOrder": [c["refdes"] for c in components],
        "ok": True,
    }


def snapshot_components(
    cli: Any,
    project: ProjectRef,
    designators: list[str],
    primitive_ids: dict[str, str] | None = None,
    *,
    workdir: Path,
    log_prefix: str = "components_snapshot",
) -> dict[str, Any]:
    """组件快照（含引脚），由 persistence_validator 共用同一真实读取路径。"""
    if not designators:
        raise InvalidInputError("designators must not be empty")
    if not project.schematic_name:
        raise InvalidInputError("project must have a resolved schematic")
    import json

    js = render_template(
        TEMPLATES / "snapshot.js",
        Path(workdir) / f"{log_prefix}_snapshot.js",
        {
            "__DESIGNATORS_JSON__": json.dumps(designators, ensure_ascii=False),
            "__PRIMITIVE_IDS_JSON__": json.dumps(primitive_ids or {}, ensure_ascii=False),
            "__SCHEMATIC_NAME__": project.schematic_name,
        },
    )
    result = cli.invoke(project.session_id, js, log_name=f"{log_prefix}_snapshot")
    if not isinstance(result, dict) or not result.get("ok"):
        raise ExecutionModuleError("component snapshot failed", {"result": result})
    return result


def _close(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) <= _EPS
    except (TypeError, ValueError):
        return False


__all__ = ["ComponentSpec", "place_all", "resolve_device", "snapshot_components"]
