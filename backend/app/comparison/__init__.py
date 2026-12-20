"""M4.3.4 多目标方案比较引擎。

硬约束不可被成本抵消；软目标按权重加权；未知目标显式传播。
"""
from __future__ import annotations

from .cases import (
    BLINK_OPTIONS,
    BLINK_REQUIREMENT,
    CASES,
    FILTER_OPTIONS,
    FILTER_REQUIREMENT,
    POWER_OPTIONS,
    POWER_REQUIREMENT,
)
from .engine import LIMITATIONS, MIN_COVERAGE, compare
from .models import (
    COMPARISON_ENGINE_VERSION,
    OBJECTIVE_META,
    OBJECTIVE_ORDER,
    ComparisonBundle,
    ComparisonReport,
    ComparisonRequirement,
    HardConstraint,
    Objective,
    OptionAssessment,
    OptionData,
    ScoreEntry,
    WeightProfile,
    canonical_json,
    default_profiles,
)

__all__ = [
    "BLINK_OPTIONS",
    "BLINK_REQUIREMENT",
    "CASES",
    "COMPARISON_ENGINE_VERSION",
    "ComparisonBundle",
    "ComparisonReport",
    "ComparisonRequirement",
    "FILTER_OPTIONS",
    "FILTER_REQUIREMENT",
    "HardConstraint",
    "LIMITATIONS",
    "MIN_COVERAGE",
    "OBJECTIVE_META",
    "OBJECTIVE_ORDER",
    "Objective",
    "OptionAssessment",
    "OptionData",
    "POWER_OPTIONS",
    "POWER_REQUIREMENT",
    "ScoreEntry",
    "WeightProfile",
    "canonical_json",
    "compare",
    "default_profiles",
]
