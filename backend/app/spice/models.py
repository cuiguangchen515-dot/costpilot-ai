"""M4.3.3 SPICE 仿真数据契约（引擎版本 m4.3.3-r1）。

- 每个案例保存输入网表、模型来源/版本、运行参数、原始输出、分析结果与失败原因；
- 仿真失败绝不允许伪装为 PASS；
- 结果状态区分 PASS / FAIL / EXECUTION_FAILED / BLOCKED / VALIDATION_FAILED。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
SPICE_ENGINE_VERSION = "m4.3.3-r1"

SimulationStatus = Literal["PASS", "FAIL", "EXECUTION_FAILED", "BLOCKED", "VALIDATION_FAILED"]
MeasurementStatus = Literal["PASS", "FAIL", "UNKNOWN"]
AnalysisKind = Literal["op", "tran", "ac", "dc_sweep", "tolerance"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelRef(_Strict):
    name: str
    kind: str
    source_ref: str
    data_version: str
    trust: Literal["VERIFIED", "REFERENCE_ONLY", "BEHAVIORAL", "UNKNOWN"] = "BEHAVIORAL"
    note: str = ""


class Measurement(_Strict):
    name: str
    value: float | None
    unit: str
    status: MeasurementStatus
    expected_min: float | None = None
    expected_max: float | None = None
    note: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "Measurement":
        if self.status == "PASS" and self.value is None:
            raise ValueError(f"{self.name}: PASS requires a value")
        if self.status == "FAIL" and self.value is None:
            raise ValueError(f"{self.name}: FAIL requires a value")
        if self.status == "UNKNOWN" and not self.note:
            raise ValueError(f"{self.name}: UNKNOWN requires a note")
        return self


class SimulationCase(_Strict):
    case_id: str
    title: str
    analysis: AnalysisKind
    netlist: str
    models: list[ModelRef] = Field(default_factory=list)
    run_parameters: dict[str, float | str] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _netlist(self) -> "SimulationCase":
        if not self.netlist.strip():
            raise ValueError("netlist must not be empty")
        if not self.models:
            raise ValueError("every case must declare its models")
        return self

    def netlist_sha256(self) -> str:
        return hashlib.sha256(self.netlist.encode("utf-8")).hexdigest()


class SimulationResult(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = SPICE_ENGINE_VERSION
    case_id: str
    title: str
    analysis: AnalysisKind
    status: SimulationStatus
    engine: str = "ngspice"
    engine_version: str = "UNKNOWN"
    command: list[str] = Field(default_factory=list)
    netlist_sha256: str
    models: list[ModelRef] = Field(default_factory=list)
    run_parameters: dict[str, float | str] = Field(default_factory=dict)
    measurements: list[Measurement] = Field(default_factory=list)
    raw_stdout: str = ""
    raw_stderr: str = ""
    log_excerpt: str = ""
    failure_reason: str = ""
    started_at: str = ""
    finished_at: str = ""
    duration_s: float = 0.0
    artifacts: dict[str, str] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "SimulationResult":
        if self.status == "PASS" and not self.measurements:
            raise ValueError("PASS requires measurements")
        if self.status == "PASS" and any(m.status != "PASS" for m in self.measurements):
            raise ValueError("PASS requires all measurements PASS")
        if self.status == "FAIL" and not any(m.status == "FAIL" for m in self.measurements):
            raise ValueError("FAIL requires a failed measurement")
        if self.status in ("EXECUTION_FAILED", "BLOCKED") and not self.failure_reason:
            raise ValueError(f"{self.status} requires failure_reason")
        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class SimulationBundle(_Strict):
    schema_version: str = SCHEMA_VERSION
    engine_version: str = SPICE_ENGINE_VERSION
    generated_by: str = "scripts/m4_3_3/run_spice.py"
    results: list[SimulationResult] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


__all__ = [
    "AnalysisKind",
    "Measurement",
    "MeasurementStatus",
    "ModelRef",
    "SCHEMA_VERSION",
    "SPICE_ENGINE_VERSION",
    "SimulationBundle",
    "SimulationCase",
    "SimulationResult",
    "SimulationStatus",
    "canonical_json",
]
