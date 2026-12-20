"""M4.3.4 多目标方案比较数据契约（引擎版本 m4.3.4-r1）。

- 硬约束独立于评分：任何硬约束失败都直接淘汰，成本权重不能抵消；
- 软目标使用 min-max 归一化 + 显式权重；
- 未知软目标不按 0 或满分处理，而是记录 coverage，覆盖率过低时不可推荐；
- 报告使用规范化 JSON + SHA256。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
COMPARISON_ENGINE_VERSION = "m4.3.4-r1"

Objective = Literal[
    "cost",
    "area",
    "power_loss",
    "efficiency",
    "thermal",
    "noise_reliability",
    "availability",
    "complexity",
    "manufacturability",
    "maintainability",
]

OBJECTIVE_ORDER: tuple[str, ...] = (
    "cost",
    "area",
    "power_loss",
    "efficiency",
    "thermal",
    "noise_reliability",
    "availability",
    "complexity",
    "manufacturability",
    "maintainability",
)

OBJECTIVE_META: dict[str, dict[str, str]] = {
    "cost": {"label": "BOM 成本", "unit": "USD", "direction": "lower_better"},
    "area": {"label": "PCB 面积", "unit": "mm^2", "direction": "lower_better"},
    "power_loss": {"label": "功耗", "unit": "W", "direction": "lower_better"},
    "efficiency": {"label": "效率", "unit": "%", "direction": "higher_better"},
    "thermal": {"label": "热设计裕量", "unit": "°C", "direction": "higher_better"},
    "noise_reliability": {"label": "噪声与可靠性", "unit": "1", "direction": "higher_better"},
    "availability": {"label": "器件可获得性", "unit": "1", "direction": "higher_better"},
    "complexity": {"label": "电路复杂度", "unit": "1", "direction": "lower_better"},
    "manufacturability": {"label": "可制造性", "unit": "1", "direction": "higher_better"},
    "maintainability": {"label": "可维护性", "unit": "1", "direction": "higher_better"},
}

HardStatus = Literal["PASS", "FAIL", "UNKNOWN"]
OptionStatus = Literal["ELIGIBLE", "INELIGIBLE", "UNKNOWN"]
ReportStatus = Literal["PASS", "NO_ELIGIBLE", "UNKNOWN"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HardConstraint(_Strict):
    constraint_id: str
    description: str
    status: HardStatus
    requirement: str
    actual: float | str | None = None
    unit: str = ""
    basis: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "HardConstraint":
        if self.status == "FAIL" and self.actual is None:
            raise ValueError(f"{self.constraint_id}: FAIL requires actual")
        if self.status == "UNKNOWN" and not self.basis:
            raise ValueError(f"{self.constraint_id}: UNKNOWN requires basis")
        return self


class ComparisonRequirement(_Strict):
    requirement_id: str
    text: str
    required_protections: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class OptionData(_Strict):
    option_id: str
    family_id: str
    title: str
    metrics: dict[str, float | None] = Field(default_factory=dict)
    hard_constraints: list[HardConstraint] = Field(default_factory=list)
    protections: dict[str, bool] = Field(default_factory=dict)
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _metrics(self) -> "OptionData":
        unknown_keys = set(self.metrics) - set(OBJECTIVE_ORDER)
        if unknown_keys:
            raise ValueError(f"unknown metrics: {sorted(unknown_keys)}")
        return self


class WeightProfile(_Strict):
    name: str
    description: str
    weights: dict[str, float]

    @model_validator(mode="after")
    def _weights(self) -> "WeightProfile":
        allowed = set(OBJECTIVE_ORDER)
        keys = set(self.weights)
        unknown = keys - allowed
        if unknown:
            raise ValueError(f"unknown weight objectives: {sorted(unknown)}")
        if any(value < 0 for value in self.weights.values()):
            raise ValueError("weights must be non-negative")
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"weights must sum to 1.0, got {total}")
        return self


class ScoreEntry(_Strict):
    objective: str
    label: str
    raw: float | None
    unit: str
    direction: str
    normalized: float | None
    weight: float
    contribution: float | None
    known: bool
    basis: str


class OptionAssessment(_Strict):
    option_id: str
    family_id: str
    title: str
    status: OptionStatus
    hard_failures: list[str] = Field(default_factory=list)
    hard_unknowns: list[str] = Field(default_factory=list)
    scores: list[ScoreEntry] = Field(default_factory=list)
    weighted_score: float | None = None
    coverage: float = 0.0
    recommended: bool = False
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "OptionAssessment":
        if self.status == "INELIGIBLE" and not self.hard_failures:
            raise ValueError(f"{self.option_id}: INELIGIBLE requires hard_failures")
        if self.status == "ELIGIBLE" and self.hard_failures:
            raise ValueError(f"{self.option_id}: ELIGIBLE must not have hard failures")
        if self.recommended and self.status != "ELIGIBLE":
            raise ValueError(f"{self.option_id}: only ELIGIBLE can be recommended")
        return self


class ComparisonReport(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = COMPARISON_ENGINE_VERSION
    requirement: ComparisonRequirement
    profile: WeightProfile
    status: ReportStatus
    options: list[OptionAssessment] = Field(default_factory=list)
    ranking: list[str] = Field(default_factory=list)
    recommended_option_id: str | None = None
    limitations: list[str] = Field(default_factory=list)
    report_sha256: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "ComparisonReport":
        ids = [option.option_id for option in self.options]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate option ids")
        if self.recommended_option_id is not None and self.recommended_option_id not in ids:
            raise ValueError("recommended option not in options")
        if self.status == "PASS" and self.recommended_option_id is None:
            raise ValueError("PASS requires a recommended option")
        if self.ranking and set(self.ranking) - set(ids):
            raise ValueError("ranking contains unknown option id")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def compute_sha256(self) -> str:
        payload = self.to_dict()
        payload["report_sha256"] = ""
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()

    def finalized(self) -> "ComparisonReport":
        return self.model_copy(update={"report_sha256": self.compute_sha256()})


class ComparisonBundle(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = COMPARISON_ENGINE_VERSION
    generated_by: str = "scripts/m4_3_4/run_comparison.py"
    reports: list[ComparisonReport] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def default_profiles() -> list[WeightProfile]:
    return [
        WeightProfile(
            name="cost_first",
            description="成本优先：BOM 成本权重最高，同时兼顾面积、复杂度与可获得性。",
            weights={
                "cost": 0.55,
                "area": 0.10,
                "complexity": 0.10,
                "availability": 0.05,
                "efficiency": 0.05,
                "manufacturability": 0.10,
                "maintainability": 0.05,
            },
        ),
        WeightProfile(
            name="reliability_first",
            description="可靠性优先：噪声/可靠性、热裕量与可获得性优先，成本权重降低但不忽略。",
            weights={
                "noise_reliability": 0.40,
                "thermal": 0.15,
                "availability": 0.15,
                "manufacturability": 0.10,
                "efficiency": 0.10,
                "cost": 0.05,
                "maintainability": 0.05,
            },
        ),
        WeightProfile(
            name="balanced",
            description="综合折中：十个维度等权，避免单一目标主导。",
            weights={name: 0.1 for name in OBJECTIVE_ORDER},
        ),
    ]


__all__ = [
    "COMPARISON_ENGINE_VERSION",
    "ComparisonBundle",
    "ComparisonReport",
    "ComparisonRequirement",
    "HardConstraint",
    "OBJECTIVE_META",
    "OBJECTIVE_ORDER",
    "Objective",
    "OptionAssessment",
    "OptionData",
    "ReportStatus",
    "SCHEMA_VERSION",
    "ScoreEntry",
    "WeightProfile",
    "canonical_json",
    "default_profiles",
]
