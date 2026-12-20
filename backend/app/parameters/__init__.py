"""M4.3.1 确定性参数计算引擎（九族）。

Requirement → Topology IR → 参数计算 → 带公式/依据/单位/容差的结果。
不做器件选型、SPICE 仿真或方案比较。
"""
from __future__ import annotations

from .calculators import (
    CRITICAL_UNKNOWNS,
    FAMILY_555,
    FAMILY_BUCK,
    FAMILY_BUFFER,
    FAMILY_CMP,
    FAMILY_LDO,
    FAMILY_MOS,
    FAMILY_MV,
    FAMILY_NINV,
    FAMILY_RC,
    Calc,
    calculator_for,
)
from .engine import (
    ENGINE_LIMITATIONS,
    calculate,
    calculate_from_inputs,
    topology_inputs,
)
from .models import (
    PARAMETER_ENGINE_VERSION,
    SCHEMA_VERSION,
    CalculationBundle,
    CalculationReport,
    ConstraintCheck,
    DesignInput,
    ParameterResult,
    Tolerance,
    canonical_json,
)
from .units import e12_ceil, e12_floor, e12_nearest

__all__ = [
    "CRITICAL_UNKNOWNS",
    "Calc",
    "CalculationBundle",
    "CalculationReport",
    "ConstraintCheck",
    "DesignInput",
    "ENGINE_LIMITATIONS",
    "FAMILY_555",
    "FAMILY_BUCK",
    "FAMILY_BUFFER",
    "FAMILY_CMP",
    "FAMILY_LDO",
    "FAMILY_MOS",
    "FAMILY_MV",
    "FAMILY_NINV",
    "FAMILY_RC",
    "PARAMETER_ENGINE_VERSION",
    "ParameterResult",
    "SCHEMA_VERSION",
    "Tolerance",
    "calculate",
    "calculate_from_inputs",
    "calculator_for",
    "canonical_json",
    "e12_ceil",
    "e12_floor",
    "e12_nearest",
    "topology_inputs",
]
