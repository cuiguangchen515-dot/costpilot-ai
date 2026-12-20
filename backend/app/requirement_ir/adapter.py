"""M3.1/M3.4 Requirement v1 → Requirement IR v2 的只读适配器。

- 不修改输入对象；
- 关键字段无法映射时返回 CONVERSION_FAILED，不生成看似完整的 v2；
- 若没有原始文本，则用 v1 数值重建文本，并明确记录 span 基准警告。
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

from .parser import parse_ir
from .schema import RequirementIR

AdapterStatus = Literal["CONVERSION_SUCCESS", "CONVERSION_WITH_WARNINGS", "CONVERSION_FAILED"]


@dataclass
class AdapterResult:
    status: AdapterStatus
    ir: RequirementIR | None = None
    warnings: list[str] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)
    input_sha256_before: str = ""
    input_sha256_after: str = ""

    @property
    def input_unchanged(self) -> bool:
        return self.input_sha256_before == self.input_sha256_after

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "warnings": self.warnings,
            "unmapped": self.unmapped,
            "input_sha256_before": self.input_sha256_before,
            "input_sha256_after": self.input_sha256_after,
            "input_unchanged": self.input_unchanged,
            "ir_sha256": self.ir.sha256() if self.ir else None,
            "ir": self.ir.to_dict() if self.ir else None,
        }


def _sha(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def adapt_v1_requirement(
    requirement: dict[str, Any], *, original_text: str | None = None
) -> AdapterResult:
    before = _sha(requirement)
    source = copy.deepcopy(requirement)
    warnings: list[str] = []
    unmapped: list[str] = []

    supply = source.get("supply") or {}
    acceptance = (source.get("constraints") or {}).get("acceptance") or {}
    voltage = supply.get("voltage_v")
    frequency_min = acceptance.get("frequency_min_hz")
    frequency_max = acceptance.get("frequency_max_hz")
    if source.get("circuit_type") != "ne555_astable":
        return AdapterResult(
            "CONVERSION_FAILED",
            warnings=[f"unsupported circuit_type: {source.get('circuit_type')!r}"],
            input_sha256_before=before,
            input_sha256_after=_sha(requirement),
        )
    if not isinstance(voltage, (int, float)) or voltage <= 0:
        return AdapterResult(
            "CONVERSION_FAILED",
            warnings=["missing or invalid supply.voltage_v"],
            input_sha256_before=before,
            input_sha256_after=_sha(requirement),
        )
    if not isinstance(frequency_min, (int, float)) or not isinstance(frequency_max, (int, float)):
        return AdapterResult(
            "CONVERSION_FAILED",
            warnings=["missing acceptance frequency range"],
            input_sha256_before=before,
            input_sha256_after=_sha(requirement),
        )

    if original_text is not None:
        text = original_text
    else:
        target = float(frequency_min)
        text = (
            f"设计一个 {float(voltage):g}V 供电的 555 无稳态多谐振荡器，"
            f"驱动红色 LED 以约 {target:g}Hz 闪烁。"
        )
        warnings.append("SPANS_USE_RECONSTRUCTED_TEXT")
    ir = parse_ir(text)
    if ir.topology.family != "timing.astable_555":
        return AdapterResult(
            "CONVERSION_FAILED",
            warnings=warnings + [f"v1 requirement did not map to timing.astable_555: {ir.topology.family}"],
            input_sha256_before=before,
            input_sha256_after=_sha(requirement),
        )
    mapped_voltage = ir.design_requirements.get("power.rails[0].voltage")
    if mapped_voltage is None or float(mapped_voltage.value) != float(voltage):
        return AdapterResult(
            "CONVERSION_FAILED",
            warnings=warnings + ["v1 supply voltage cannot be reproduced from text"],
            input_sha256_before=before,
            input_sha256_after=_sha(requirement),
        )

    optional_v1_paths = [
        "supply.tolerance_pct",
        "supply.current_max_ma",
        "outputs[].load_ma",
        "constraints.real_parts_only",
        "constraints.editable_schematic",
        "constraints.acceptance.duty_*",
        "constraints.acceptance.led_current_*",
    ]
    unmapped.extend(optional_v1_paths)
    warnings.append("V1_OPTIONAL_FIELDS_NOT_MAPPED")
    if source.get("status") == "NEEDS_REVIEW":
        warnings.append("V1_REQUIREMENT_WAS_NEEDS_REVIEW")
    status: AdapterStatus = "CONVERSION_WITH_WARNINGS" if warnings else "CONVERSION_SUCCESS"
    after = _sha(requirement)
    if before != after:
        return AdapterResult(
            "CONVERSION_FAILED",
            warnings=warnings + ["adapter mutated the input requirement"],
            input_sha256_before=before,
            input_sha256_after=after,
        )
    return AdapterResult(
        status=status,
        ir=ir,
        warnings=warnings,
        unmapped=unmapped,
        input_sha256_before=before,
        input_sha256_after=after,
    )


__all__ = ["AdapterResult", "AdapterStatus", "adapt_v1_requirement"]
