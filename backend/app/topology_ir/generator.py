"""M4.2 候选拓扑生成器。

输入：
- Requirement IR v2（只读）；
- 或显式结构化需求 ``StructuredRequirement``（每个参数必须带 evidence_ref）。

输出：``CandidateSet``。同一输入、同一协议版本必须得到逐字节相同的规范化 JSON。

候选状态语义：
- ``SUPPORTED``   ：结构、必需参数、适用性检查均满足；
- ``NEEDS_INPUT`` ：拓扑族匹配但缺少必要参数，不得用默认值补齐；
- ``UNSUPPORTED`` ：不满足硬性适用条件，或 M4.2 不覆盖该功能。
"""
from __future__ import annotations

from typing import Mapping

from app.requirement_ir.schema import RequirementIR

from .adapter import (
    function_for_requirement_ir,
    params_from_requirement_ir,
    params_from_structured,
)
from .families import FAMILIES, LIMIT_PORT_BINDING, evaluate_required, families_for_function
from .schema import (
    CandidateEvaluation,
    CandidateSet,
    ParamValue,
    Provenance,
    StructuredRequirement,
    TopologyIR,
)

DEFAULT_NOTES = (
    "候选按 family_id 确定性排序；顺序不代表推荐或用户选择。",
    "M4.2 不执行器件选型、真实 EDA 生成或方案比较；选型与比较属于 M4.3/M4.4。",
)


def _evaluate(
    family_id: str,
    params: Mapping[str, ParamValue],
    provenance: Provenance,
) -> CandidateEvaluation:
    spec = FAMILIES[family_id]
    violations = spec.check(params)
    if violations:
        return CandidateEvaluation(
            family_id=spec.family_id,
            family_version=spec.version,
            category=spec.category,
            status="UNSUPPORTED",
            reasons=violations,
            missing=[],
            topology_ir=None,
        )
    missing = evaluate_required(family_id, params)
    status = "NEEDS_INPUT" if missing else "SUPPORTED"
    draft = spec.build(params)
    topology_ir = TopologyIR(
        family_id=spec.family_id,
        family_version=spec.version,
        category=spec.category,
        status=status,
        ports=draft.ports,
        modules=draft.modules,
        connections=draft.connections,
        conditions=draft.conditions,
        parameters=draft.parameters,
        validation_rules=list(spec.validation_rules),
        unsupported_conditions=list(spec.unsupported_conditions),
        missing=missing,
        assumptions=draft.assumptions,
        provenance=provenance,
        limitations=[*draft.limitations, LIMIT_PORT_BINDING],
    )
    return CandidateEvaluation(
        family_id=spec.family_id,
        family_version=spec.version,
        category=spec.category,
        status=status,
        reasons=[],
        missing=missing,
        topology_ir=topology_ir,
    )


def _build_candidate_set(
    *,
    function: str,
    params: Mapping[str, ParamValue],
    provenance: Provenance,
    notes: list[str],
) -> CandidateSet:
    family_ids = families_for_function(function)
    candidates = [_evaluate(family_id, params, provenance) for family_id in family_ids]
    candidates.sort(key=lambda c: c.family_id)
    if candidates:
        if any(c.status == "SUPPORTED" for c in candidates):
            overall = "SUPPORTED"
        elif any(c.status == "NEEDS_INPUT" for c in candidates):
            overall = "NEEDS_INPUT"
        else:
            overall = "UNSUPPORTED"
    else:
        overall = "UNSUPPORTED"
        notes = notes + [
            f"M4.2 未覆盖功能 {function!r}：不生成候选，也不猜测拓扑。"
        ]
    return CandidateSet(
        requirement_sha256=provenance.input_sha256,
        provenance_source=provenance.source,
        function=function,
        overall_status=overall,
        candidates=candidates,
        notes=notes,
    )


def generate_from_requirement_ir(ir: RequirementIR) -> CandidateSet:
    if not isinstance(ir, RequirementIR):
        raise TypeError("generate_from_requirement_ir expects a RequirementIR")
    sha_before = ir.sha256()
    params = params_from_requirement_ir(ir)
    function = function_for_requirement_ir(ir)
    provenance = Provenance(
        source="REQUIREMENT_IR",
        requirement_ir_sha256=sha_before,
        requirement_family=ir.topology.family,
        input_sha256=sha_before,
    )
    candidate_set = _build_candidate_set(
        function=function, params=params, provenance=provenance, notes=list(DEFAULT_NOTES)
    )
    if ir.sha256() != sha_before:
        raise RuntimeError("Requirement IR was mutated during candidate generation")
    return candidate_set


def generate_from_structured(sr: StructuredRequirement) -> CandidateSet:
    if not isinstance(sr, StructuredRequirement):
        raise TypeError("generate_from_structured expects a StructuredRequirement")
    sha = sr.sha256()
    params = params_from_structured(sr)
    provenance = Provenance(source="STRUCTURED_INPUT", input_sha256=sha)
    return _build_candidate_set(
        function=sr.function, params=params, provenance=provenance, notes=list(DEFAULT_NOTES)
    )


def missing_names(candidate: CandidateEvaluation) -> list[str]:
    return [item.name for item in candidate.missing]


def parse_missing_name(name: str) -> list[str]:
    """把 ``one_of:a|b`` 展开为候选参数列表。"""
    if name.startswith("one_of:"):
        return name[len("one_of:") :].split("|")
    return [name]


__all__ = [
    "DEFAULT_NOTES",
    "generate_from_requirement_ir",
    "generate_from_structured",
    "missing_names",
    "parse_missing_name",
]
