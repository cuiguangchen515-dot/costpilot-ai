"""IR v2 路径 lint。

只允许文档中冻结的完整路径；缩写路径（`supply.voltage`、
`current_capability`、`led_forward_voltage`、`string_config`）一律拒绝。
"""
from __future__ import annotations

from typing import Literal

FieldType = Literal["number", "range", "text", "boolean"]

PATH_TYPES: dict[str, FieldType] = {
    "power.rails[0].voltage": "number",
    "power.input.voltage": "number",
    "power.input.voltage_range": "range",
    "power.output.voltage": "number",
    "power.output.current": "number",
    "power.current_capability": "number",
    "power.efficiency_priority": "text",
    "power.noise_priority": "text",
    "performance.frequency": "number",
    "performance.frequency_tolerance": "number",
    "performance.duty_cycle": "number",
    "performance.output_current": "number",
    "performance.cutoff_frequency": "number",
    "performance.order": "number",
    "performance.tolerance": "number",
    "performance.bandwidth": "number",
    "performance.gain": "number",
    "performance.gain_tolerance": "number",
    "io.inputs[0].signal_type": "text",
    "io.inputs[0].range": "range",
    "io.inputs[0].source_impedance": "number",
    "io.outputs[0].type": "text",
    "io.outputs[0].load": "number",
    "io.outputs[0].range": "range",
    "io.outputs[0].led_forward_voltage": "number",
    "io.outputs[0].string_config": "text",
    "constraints.temperature_c": "range",
    "constraints.ambient_temperature_c": "range",
    "constraints.package": "text",
    "constraints.topology_preference": "text",
    "constraints.cost_priority": "text",
    "constraints.driver_preference": "text",
}

META_PATHS: set[str] = {"intent.function", "topology.family", "topology.device_hint", "topology.implementation_hint"}


class PathLintError(ValueError):
    """未知路径或路径类型错误。"""


def lint_path(path: str, *, allow_meta: bool = False) -> FieldType:
    if allow_meta and path in META_PATHS:
        return "text"
    if path not in PATH_TYPES:
        raise PathLintError(f"unknown IR path: {path!r}")
    return PATH_TYPES[path]


def require_paths(paths: list[str], *, allow_meta: bool = False) -> None:
    errors = []
    for path in paths:
        try:
            lint_path(path, allow_meta=allow_meta)
        except PathLintError as exc:
            errors.append(str(exc))
    if errors:
        raise PathLintError("; ".join(errors))


__all__ = ["META_PATHS", "PATH_TYPES", "PathLintError", "FieldType", "lint_path", "require_paths"]
