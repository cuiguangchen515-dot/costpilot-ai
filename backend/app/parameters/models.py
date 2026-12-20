"""M4.3.1 参数计算引擎的数据契约（引擎版本 m4.3.1-r1）。

设计原则：
- 每个计算结果必须携带公式、依据、输入、单位与计算步骤；
- 典型值 / 最小值 / 最大值使用同名的三条记录，``kind`` 区分；
- 缺少输入时结果状态为 ``UNKNOWN``，不得用默认值冒充真实参数；
- 器件相关参数（热阻、GBW、Rds(on)、Vgs(th) 等）在缺少真实器件数据时
  保持 ``UNKNOWN``，由 M4.3.2 选型后补全；
- 报告使用规范化 JSON 计算 SHA256，便于确定性回放。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
PARAMETER_ENGINE_VERSION = "m4.3.1-r1"

CalcStatus = Literal["PASS", "NEEDS_INPUT", "UNKNOWN", "UNSUPPORTED", "VALIDATION_FAILED"]
ValueStatus = Literal["OK", "UNKNOWN", "NOT_APPLICABLE"]
ValueKind = Literal["TYP", "MIN", "MAX"]
CheckStatus = Literal["PASS", "FAIL", "UNKNOWN"]
Severity = Literal["HARD", "SOFT"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Tolerance(_Strict):
    """容差：相对标称值的百分比；缺省表示未提供容差数据。"""

    minus_pct: float | None = None
    plus_pct: float | None = None
    basis: str = ""

    @model_validator(mode="after")
    def _ordered(self) -> "Tolerance":
        if self.minus_pct is not None and self.minus_pct < 0:
            raise ValueError("minus_pct must be >= 0")
        if self.plus_pct is not None and self.plus_pct < 0:
            raise ValueError("plus_pct must be >= 0")
        return self


class ParameterResult(_Strict):
    name: str
    symbol: str
    value: float | None
    unit: str
    status: ValueStatus
    kind: ValueKind = "TYP"
    formula_id: str | None = None
    formula: str | None = None
    basis: str | None = None
    inputs: dict[str, float] = Field(default_factory=dict)
    steps: list[str] = Field(default_factory=list)
    tolerance: Tolerance | None = None
    note: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "ParameterResult":
        if self.status == "OK":
            if self.value is None:
                raise ValueError(f"{self.name}/{self.kind}: OK requires a value")
            if not self.unit:
                raise ValueError(f"{self.name}/{self.kind}: OK requires a unit")
            if not self.formula_id or not self.formula:
                raise ValueError(f"{self.name}/{self.kind}: OK requires formula_id and formula")
            if not self.basis:
                raise ValueError(f"{self.name}/{self.kind}: OK requires a basis")
        else:
            if self.value is not None:
                raise ValueError(f"{self.name}/{self.kind}: non-OK must not carry a value")
            if not self.note:
                raise ValueError(f"{self.name}/{self.kind}: non-OK requires a note")
        return self


class ConstraintCheck(_Strict):
    check_id: str
    description: str
    status: CheckStatus
    severity: Severity = "HARD"
    actual: float | None = None
    limit: float | None = None
    unit: str = ""
    basis: str = ""
    note: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "ConstraintCheck":
        if self.status == "PASS" and self.actual is None:
            raise ValueError(f"{self.check_id}: PASS requires actual value")
        if self.status == "FAIL" and self.actual is None:
            raise ValueError(f"{self.check_id}: FAIL requires actual value")
        return self


class CalculationReport(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = PARAMETER_ENGINE_VERSION
    family_id: str
    family_version: str
    topology_sha256: str = ""
    input_sha256: str = ""
    status: CalcStatus
    results: list[ParameterResult] = Field(default_factory=list)
    constraints: list[ConstraintCheck] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    design_inputs: dict[str, float] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    report_sha256: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "CalculationReport":
        keys = [(r.name, r.kind) for r in self.results]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate (name, kind) results")
        if self.status == "NEEDS_INPUT" and not self.missing_inputs:
            raise ValueError("NEEDS_INPUT requires missing_inputs")
        if self.status == "PASS" and self.missing_inputs:
            raise ValueError("PASS must not carry missing_inputs")
        if self.status == "UNSUPPORTED" and not any(
            c.status == "FAIL" and c.severity == "HARD" for c in self.constraints
        ):
            raise ValueError("UNSUPPORTED requires a failed HARD constraint")
        if self.status == "VALIDATION_FAILED" and not any(
            c.status == "FAIL" for c in self.constraints
        ):
            raise ValueError("VALIDATION_FAILED requires a failed constraint")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def canonical(self) -> str:
        return canonical_json(self.to_dict())

    def compute_sha256(self) -> str:
        payload = self.to_dict()
        payload["report_sha256"] = ""
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()

    def finalized(self) -> "CalculationReport":
        return self.model_copy(update={"report_sha256": self.compute_sha256()})


class DesignInput(_Strict):
    """设计输入（元件取值/器件参数）：必须标明来源，禁止无依据数值。"""

    name: str
    value: float
    unit: str
    source: str
    note: str = ""


class CalculationBundle(_Strict):
    """一次阶段运行的汇总：每个拓扑族一份报告。"""

    schema_version: str = SCHEMA_VERSION
    engine_version: str = PARAMETER_ENGINE_VERSION
    generated_by: str = "scripts/m4_3_1/run_parameters.py"
    reports: list[CalculationReport] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _unique(self) -> "CalculationBundle":
        ids = [r.family_id for r in self.reports]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate family reports")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


__all__ = [
    "CalculationBundle",
    "CalculationReport",
    "CalcStatus",
    "CheckStatus",
    "ConstraintCheck",
    "DesignInput",
    "PARAMETER_ENGINE_VERSION",
    "ParameterResult",
    "SCHEMA_VERSION",
    "Tolerance",
    "ValueKind",
    "ValueStatus",
    "canonical_json",
]
