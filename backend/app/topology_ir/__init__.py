"""M4.2 多拓扑电路规划引擎。

Requirement IR → Topology Candidate Generator → Topology IR → NetlistPlan（规划级）。

不选型、不做器件参数核验、不执行真实 EDA、不进入 M4.3。
"""
from __future__ import annotations

from .adapter import (
    function_for_requirement_ir,
    params_from_requirement_ir,
    params_from_structured,
    structured_param_dict,
)
from .bindings import NE555_REAL_PIN_BINDING
from .families import (
    CATEGORIES,
    FAMILIES,
    FAMILY_IDS,
    FUNCTION_FAMILIES,
    FamilySpec,
    evaluate_required,
    families_for_function,
    get_family,
)
from .generator import (
    generate_from_requirement_ir,
    generate_from_structured,
    missing_names,
    parse_missing_name,
)
from .netlist import ConversionResult, ModuleBinding, to_netlist_plan
from .schema import (
    SCHEMA_VERSION,
    TOPOLOGY_IR_VERSION,
    CandidateEvaluation,
    CandidateSet,
    MissingParam,
    Module,
    ParamValue,
    Port,
    Provenance,
    StructuredParam,
    StructuredRequirement,
    TopologyIR,
    TopologyNet,
    ValidationRule,
    canonical_json,
)
from .serialize import (
    dump_candidate_set,
    dump_topology_ir,
    load_candidate_set,
    load_topology_ir,
    replay_candidate_set,
    replay_topology_ir,
)

__all__ = [
    "CATEGORIES",
    "CANDIDATES_NOTE",
    "ConversionResult",
    "FAMILIES",
    "FAMILY_IDS",
    "FUNCTION_FAMILIES",
    "FamilySpec",
    "MissingParam",
    "Module",
    "ModuleBinding",
    "NE555_REAL_PIN_BINDING",
    "ParamValue",
    "Port",
    "Provenance",
    "SCHEMA_VERSION",
    "StructuredParam",
    "StructuredRequirement",
    "TOPOLOGY_IR_VERSION",
    "TopologyIR",
    "TopologyNet",
    "ValidationRule",
    "canonical_json",
    "dump_candidate_set",
    "dump_topology_ir",
    "evaluate_required",
    "families_for_function",
    "function_for_requirement_ir",
    "generate_from_requirement_ir",
    "generate_from_structured",
    "get_family",
    "load_candidate_set",
    "load_topology_ir",
    "missing_names",
    "params_from_requirement_ir",
    "params_from_structured",
    "parse_missing_name",
    "replay_candidate_set",
    "replay_topology_ir",
    "structured_param_dict",
    "to_netlist_plan",
]

CANDIDATES_NOTE = "候选按 family_id 排序；顺序不代表推荐或用户选择。"
