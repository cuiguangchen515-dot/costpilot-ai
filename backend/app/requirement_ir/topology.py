"""五类拓扑族的冻结参数清单（M4.1-R2 第 4 节）。

`planning_required` 的每一项是一个“满足其一即可”的分组。
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TopologyFamily:
    family: str
    supported: bool
    classification_required: tuple[str, ...]
    planning_required: tuple[tuple[str, ...], ...]
    optional: tuple[str, ...]
    notes: str = ""

    def as_dict(self) -> dict:
        return {
            "family": self.family,
            "supported": self.supported,
            "classification_required": list(self.classification_required),
            "planning_required": [list(group) for group in self.planning_required],
            "optional": list(self.optional),
            "notes": self.notes,
        }


TOPOLOGY_FAMILIES: dict[str, TopologyFamily] = {
    "timing.astable_555": TopologyFamily(
        family="timing.astable_555",
        supported=True,
        classification_required=("intent.function=oscillate_astable", "topology.device_hint=555_timer"),
        planning_required=(
            ("power.rails[0].voltage",),
            ("performance.frequency",),
            ("io.outputs[0].type",),
            ("io.outputs[0].load", "performance.output_current"),
        ),
        optional=(
            "performance.duty_cycle",
            "performance.frequency_tolerance",
            "constraints.temperature_c",
            "constraints.package",
        ),
    ),
    "analog.buffer_unity": TopologyFamily(
        family="analog.buffer_unity",
        supported=True,
        classification_required=(
            "intent.function=voltage_buffer",
            "performance.gain=1.0",
            "io.inputs[0].signal_type=analog_voltage",
        ),
        planning_required=(
            ("power.rails[0].voltage",),
            ("io.inputs[0].range",),
            ("io.outputs[0].load",),
            ("performance.bandwidth",),
        ),
        optional=(
            "io.outputs[0].range",
            "performance.gain_tolerance",
            "constraints.temperature_c",
            "constraints.package",
        ),
        notes="输入共模、输出摆幅、GBW、压摆率、失调属于 M4.2 器件约束",
    ),
    "analog.lowpass_rc": TopologyFamily(
        family="analog.lowpass_rc",
        supported=True,
        classification_required=(
            "intent.function=low_pass_filter",
            "topology.implementation_hint=RC",
            "io.inputs[0].signal_type=analog",
        ),
        planning_required=(
            ("performance.cutoff_frequency",),
            ("io.inputs[0].source_impedance",),
            ("io.outputs[0].load",),
        ),
        optional=(
            "performance.order",
            "performance.tolerance",
            "constraints.temperature_c",
            "constraints.package",
        ),
        notes="R/C 具体取值由 M4.2 计算",
    ),
    "power.ldo_linear": TopologyFamily(
        family="power.ldo_linear",
        supported=True,
        classification_required=(
            "intent.function=voltage_regulation",
            "power.input.voltage>power.output.voltage",
            "topology.implementation_hint=linear_ldo_or_switching_excluded",
        ),
        planning_required=(
            ("power.input.voltage_range",),
            ("power.output.voltage",),
            ("power.output.current",),
            ("constraints.ambient_temperature_c",),
            ("constraints.topology_preference",),
        ),
        optional=(
            "power.efficiency_priority",
            "power.noise_priority",
            "constraints.package",
            "constraints.cost_priority",
        ),
        notes="仅给电压/电流时 LDO 与 Buck 可能同时成立",
    ),
    "led.constant_current": TopologyFamily(
        family="led.constant_current",
        supported=True,
        classification_required=(
            "intent.function=constant_current_drive",
            "io.outputs[0].type=LED",
            "performance.output_current",
        ),
        planning_required=(
            ("power.rails[0].voltage",),
            ("power.current_capability",),
            ("io.outputs[0].led_forward_voltage",),
            ("io.outputs[0].string_config",),
        ),
        optional=(
            "performance.dimming",
            "performance.current_tolerance",
            "constraints.driver_preference",
            "constraints.temperature_c",
            "constraints.package",
        ),
        notes="不得仅凭电流值自动选定电阻或恒流器件",
    ),
    "power.buck_switching": TopologyFamily(
        family="power.buck_switching",
        supported=False,
        classification_required=(),
        planning_required=(),
        optional=(),
        notes="候选路径，M4.1 不宣称可进入 M4.2",
    ),
    "analog.comparator": TopologyFamily(
        family="analog.comparator",
        supported=False,
        classification_required=(),
        planning_required=(),
        optional=(),
        notes="R9 明确不支持",
    ),
}

SUPPORTED_FAMILIES = tuple(name for name, item in TOPOLOGY_FAMILIES.items() if item.supported)


def _present(fields: dict, path: str) -> bool:
    item = fields.get(path)
    if item is None:
        return False
    status = getattr(item, "value_status", None)
    return status not in ("UNKNOWN", "NOT_APPLICABLE")


def missing_planning_groups(family: str, fields: dict) -> list[list[str]]:
    """返回未满足的 planning_required 分组（UNKNOWN 不算满足）。"""
    spec = TOPOLOGY_FAMILIES[family]
    missing: list[list[str]] = []
    for group in spec.planning_required:
        if not any(_present(fields, path) for path in group):
            missing.append(list(group))
    return missing


def priority_for(family: str | None, path: str) -> str:
    if family and family in TOPOLOGY_FAMILIES:
        spec = TOPOLOGY_FAMILIES[family]
        for group in spec.planning_required:
            if path in group:
                return "planning_required"
        if path in spec.optional:
            return "optional"
        for item in spec.classification_required:
            if item.split("=")[0] == path:
                return "classification_required"
    return "optional"


__all__ = [
    "SUPPORTED_FAMILIES",
    "TOPOLOGY_FAMILIES",
    "TopologyFamily",
    "missing_planning_groups",
    "priority_for",
]
