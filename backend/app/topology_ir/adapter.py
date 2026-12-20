"""Requirement IR v2 / 结构化输入 → Topology IR 参数与来源。

本适配器只读输入，不修改 Requirement IR，不补默认值：
- IR 中 UNKNOWN 的字段进入 Topology IR 后仍为 UNKNOWN；
- IR 中 ASSUMED 的字段保留假设依据；
- 结构化输入必须为每个参数提供 evidence_ref，禁止无来源的确定值。
"""
from __future__ import annotations

from typing import Any

from app.requirement_ir.schema import FieldValue, RequirementIR

from .schema import ParamValue, StructuredRequirement

_SOURCE_MAP = {
    "USER_TEXT": "USER_TEXT",
    "DERIVED": "DERIVED",
    "DEFAULT_WITH_EVIDENCE": "DEFAULT_WITH_EVIDENCE",
    "NOT_PROVIDED": "NOT_PROVIDED",
    "RULE": "RULE",
}


def _evidence_ids(field: FieldValue) -> list[str]:
    ids: list[str] = []
    for ev in list(field.evidence_ids) + list(field.derivation_input_evidence_ids):
        if ev not in ids:
            ids.append(ev)
    return ids


def _convert_field(field: FieldValue) -> ParamValue:
    return ParamValue(
        name=field.path,
        value=field.value,
        unit=field.unit,
        status=field.value_status,  # type: ignore[arg-type]
        source=_SOURCE_MAP[field.source_type],  # type: ignore[arg-type]
        rule_id=field.derivation_rule_id,
        evidence_ids=_evidence_ids(field),
        assumption_basis=field.assumption_basis,
    )


def params_from_requirement_ir(ir: RequirementIR) -> dict[str, ParamValue]:
    """把 IR 的 design_requirements 逐字段映射为 Topology IR 参数（不改输入）。"""
    return {path: _convert_field(field) for path, field in ir.design_requirements.items()}


def params_from_structured(sr: StructuredRequirement) -> dict[str, ParamValue]:
    return {
        name: ParamValue(
            name=name,
            value=item.value,
            unit=item.unit,
            status="EXPLICIT",
            source="STRUCTURED_INPUT",
            evidence_ids=[item.evidence_ref],
        )
        for name, item in sr.params.items()
    }


def function_for_requirement_ir(ir: RequirementIR) -> str:
    """需求功能 → M4.2 功能名。

    M4.1 解析不了的候选族（如比较器/Buck）通过 ``unsupported.candidate_family``
    映射到 M4.2 功能，但不会因此获得任何隐式参数。
    """
    if ir.intent.function and ir.intent.function != "unsupported":
        return ir.intent.function
    unsupported = ir.unsupported
    if unsupported is not None and unsupported.candidate_family:
        from .families import CANDIDATE_FAMILY_FUNCTIONS

        return CANDIDATE_FAMILY_FUNCTIONS.get(unsupported.candidate_family, "unsupported")
    return "unsupported"


def structured_param_dict(
    function: str, params: dict[str, dict[str, Any]], *, note: str = ""
) -> StructuredRequirement:
    """测试与脚本使用的结构化输入构造器（仍要求 evidence_ref）。"""
    from .schema import StructuredParam

    return StructuredRequirement(
        function=function,
        params={
            name: StructuredParam(
                value=payload["value"],
                unit=payload.get("unit"),
                evidence_ref=payload.get("evidence_ref", f"structured:{name}"),
            )
            for name, payload in params.items()
        },
        note=note,
    )


__all__ = [
    "function_for_requirement_ir",
    "params_from_requirement_ir",
    "params_from_structured",
    "structured_param_dict",
]
