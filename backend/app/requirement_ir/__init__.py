"""M4.1 Requirement IR v2：确定性需求理解（不选型、不生成 NetlistPlan、不执行 EDA）。"""
from __future__ import annotations

from .adapter import adapt_v1_requirement
from .device_params import DeviceParameter, DeviceParameterModel, DeviceSource
from .lint import PATH_TYPES, PathLintError, lint_path
from .metrics import (
    MetricResult,
    evidence_coverage,
    held_out_metrics,
    required_field_metrics,
    status_metrics,
)
from .parser import FIXED_CASES, R8_TEMPLATE, R8_VARIANTS, fixed_case_map, parse_ir
from .schema import (
    RULE_SET_VERSION,
    SCHEMA_VERSION,
    FieldValue,
    RequirementIR,
    canonical_json,
)
from .topology import SUPPORTED_FAMILIES, TOPOLOGY_FAMILIES

__all__ = [
    "DeviceParameter",
    "DeviceParameterModel",
    "DeviceSource",
    "FIXED_CASES",
    "FieldValue",
    "MetricResult",
    "PATH_TYPES",
    "PathLintError",
    "R8_TEMPLATE",
    "R8_VARIANTS",
    "RULE_SET_VERSION",
    "RequirementIR",
    "SCHEMA_VERSION",
    "SUPPORTED_FAMILIES",
    "TOPOLOGY_FAMILIES",
    "adapt_v1_requirement",
    "canonical_json",
    "evidence_coverage",
    "fixed_case_map",
    "held_out_metrics",
    "lint_path",
    "parse_ir",
    "required_field_metrics",
    "status_metrics",
]
