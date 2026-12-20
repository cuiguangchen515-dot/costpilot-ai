"""P0.1 DesignTask 数据模型与状态语义。

依据 ``docs/p0_1_trace_contract.md``（正式冻结 ``p0.1-r1``）：

- 固定 10 阶段顺序与状态枚举；
- ``task.json`` 是 Trace 的产品投影，冲突时以 Trace 为准；
- 精确结果到 Trace 状态的映射不可被调用方改写；
- ``applicable=false`` 仅允许三种原因，且不得在失败后改判。

本模块只做数据定义、序列化与校验，不做文件 IO，也不写 Trace。
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

# ------------------------------------------------------------------ 常量
SCHEMA_VERSION = "p0.1"
CONTRACT_VERSION = "p0.1-r1"
CAPABILITY_MATRIX_VERSION = "p0-cap-r1"
TRACE_FILENAME = "execution_trace.jsonl"

TASK_TYPES = ("NEW_DESIGN", "MODIFY_DESIGN")

TASK_STATUSES = (
    "CREATED",
    "RUNNING",
    "PASS",
    "NEEDS_INPUT",
    "UNSUPPORTED",
    "BLOCKED",
    "VALIDATION_FAILED",
    "EXECUTION_FAILED",
    "FAILED",
)

STAGE_STATUSES = (
    "PENDING",
    "RUNNING",
    "PASS",
    "NEEDS_INPUT",
    "UNSUPPORTED",
    "BLOCKED",
    "VALIDATION_FAILED",
    "EXECUTION_FAILED",
    "FAILED",
    "SKIPPED",
)

STAGE_ORDER = (
    "REQUIREMENT",
    "TOPOLOGY_PLAN",
    "PARAMETER_CALC",
    "COMPONENT_SELECTION",
    "SPICE_SIMULATION",
    "OPTION_COMPARISON",
    "EDA_BINDING",
    "SCHEMATIC_GENERATION",
    "NETLIST_VALIDATION",
    "MODIFICATION",
)

STAGE_ARTIFACT_KIND = {
    "REQUIREMENT": "requirement_ir",
    "TOPOLOGY_PLAN": "topology_ir",
    "PARAMETER_CALC": "parameter_report",
    "COMPONENT_SELECTION": "selection_report",
    "SPICE_SIMULATION": "spice_report",
    "OPTION_COMPARISON": "comparison_report",
    "EDA_BINDING": "schematic_plan",
    "SCHEMATIC_GENERATION": "eda_manifest",
    "NETLIST_VALIDATION": "validation_report",
    "MODIFICATION": "change_plan",
}

ARTIFACT_KINDS = (
    "requirement_ir",
    "topology_ir",
    "candidate_set",
    "netlist_plan",
    "parameter_report",
    "selection_report",
    "spice_report",
    "comparison_report",
    "schematic_plan",
    "eda_manifest",
    "actual_netlist",
    "validation_report",
    "change_plan",
    "persistence_report",
    "trace",
)

APPLICABILITY_CODES = (
    "NO_SPICE_MODEL",
    "NO_EDA_BINDING",
    "OUT_OF_VERIFIED_SCOPE",
)

TARGET_DIMENSIONS = (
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

# 契约第 5 节：P0 精确结果 → Trace 状态的冻结映射。
TRACE_STATUS_BY_OUTCOME: dict[str, str] = {
    "PASS": "PASS",
    "NEEDS_INPUT": "UNKNOWN",
    "UNSUPPORTED": "UNKNOWN",
    "BLOCKED": "UNKNOWN",
    "VALIDATION_FAILED": "FAIL",
    "EXECUTION_FAILED": "FAIL",
    "FAILED": "FAIL",
    "SKIPPED": "SKIPPED",
}

FAILED_STATUSES = frozenset({"VALIDATION_FAILED", "EXECUTION_FAILED", "FAILED"})
RETRYABLE_STATUSES = frozenset({"NEEDS_INPUT", "BLOCKED"})
TERMINAL_TASK_STATUSES = frozenset(
    {"PASS", "UNSUPPORTED", "VALIDATION_FAILED", "EXECUTION_FAILED", "FAILED"}
)
ERROR_REQUIRED_STATUSES = FAILED_STATUSES | frozenset({"NEEDS_INPUT", "BLOCKED", "UNSUPPORTED"})

TRACE_STATUSES = frozenset({"NOT_STARTED", "RUNNING", "COMPLETE", "INCOMPLETE", "FAIL", "PASS", "UNKNOWN", "SKIPPED"})

DESIGN_ID_RE = re.compile(r"^d-[0-9a-f]{32}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class TaskValidationError(ValueError):
    """task.json 或内存对象不符合 P0.1 契约。"""


# ------------------------------------------------------------------ 工具
def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_design_id() -> str:
    return f"d-{uuid.uuid4().hex}"


def balanced_weights() -> dict[str, float]:
    share = 1.0 / len(TARGET_DIMENSIONS)
    return {key: share for key in TARGET_DIMENSIONS}


def validate_weights(weights: Any) -> dict[str, float]:
    if not isinstance(weights, dict) or not weights:
        raise TaskValidationError("preferences.weights must be a non-empty object")
    unknown = sorted(set(weights) - set(TARGET_DIMENSIONS))
    if unknown:
        raise TaskValidationError(f"preferences.weights has unknown dimensions: {unknown}")
    clean: dict[str, float] = {}
    for key, value in weights.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TaskValidationError(f"preferences.weights[{key!r}] must be a number")
        number = float(value)
        if number < 0.0 or number > 1.0:
            raise TaskValidationError(f"preferences.weights[{key!r}] out of range [0, 1]")
        clean[key] = number
    total = sum(clean.values())
    if abs(total - 1.0) > 1e-6:
        raise TaskValidationError(f"preferences.weights must sum to 1.0, got {total:.9f}")
    return clean


def preferences_hash(weights: dict[str, float]) -> str:
    return sha256_text(canonical_json(weights))


def trace_status_for(outcome: str) -> str:
    try:
        return TRACE_STATUS_BY_OUTCOME[outcome]
    except KeyError as exc:
        raise TaskValidationError(f"no trace status mapping for outcome {outcome!r}") from exc


# ------------------------------------------------------------- requirement
@dataclass
class RequirementSpec:
    text: str
    text_sha256: str
    normalized: bool = True

    @classmethod
    def create(cls, text: str, *, normalized: bool = True) -> "RequirementSpec":
        if not isinstance(text, str) or not text.strip():
            raise TaskValidationError("requirement.text must be a non-empty string")
        if not normalized:
            raise TaskValidationError(
                "P0.2 requires the requirement text to be normalized before task creation"
            )
        return cls(text=text, text_sha256=sha256_text(text), normalized=True)

    def validate(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise TaskValidationError("requirement.text must be a non-empty string")
        if not isinstance(self.normalized, bool):
            raise TaskValidationError("requirement.normalized must be a boolean")
        if self.text_sha256 != sha256_text(self.text):
            raise TaskValidationError("requirement.text_sha256 does not match requirement.text")

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "text_sha256": self.text_sha256,
            "normalized": self.normalized,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "RequirementSpec":
        return cls(
            text=payload.get("text", ""),
            text_sha256=payload.get("text_sha256", ""),
            normalized=payload.get("normalized", True),
        )


# ------------------------------------------------------------- preferences
@dataclass
class PreferenceSpec:
    profile: str
    weights: dict[str, float]
    source: str
    preferences_hash: str

    @classmethod
    def create(
        cls,
        weights: dict[str, float] | None = None,
        *,
        profile: str = "balanced",
        source: str = "preset",
    ) -> "PreferenceSpec":
        if not isinstance(profile, str) or not profile.strip():
            raise TaskValidationError("preferences.profile must be a non-empty string")
        if not isinstance(source, str) or not source.strip():
            raise TaskValidationError("preferences.source must be a non-empty string")
        clean = validate_weights(dict(weights) if weights else balanced_weights())
        return cls(
            profile=profile,
            weights=clean,
            source=source,
            preferences_hash=preferences_hash(clean),
        )

    def validate(self) -> None:
        if not isinstance(self.profile, str) or not self.profile.strip():
            raise TaskValidationError("preferences.profile must be a non-empty string")
        if not isinstance(self.source, str) or not self.source.strip():
            raise TaskValidationError("preferences.source must be a non-empty string")
        clean = validate_weights(self.weights)
        if self.preferences_hash != preferences_hash(clean):
            raise TaskValidationError("preferences.preferences_hash does not match weights")

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "weights": dict(self.weights),
            "source": self.source,
            "preferences_hash": self.preferences_hash,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PreferenceSpec":
        return cls(
            profile=payload.get("profile", ""),
            weights=dict(payload.get("weights") or {}),
            source=payload.get("source", ""),
            preferences_hash=payload.get("preferences_hash", ""),
        )


# ------------------------------------------------------------------ errors
@dataclass
class ErrorRecord:
    error_id: str
    stage: str
    attempt: int
    code: str
    message: str
    detail_ref: str | None = None

    def validate(self) -> None:
        if not isinstance(self.error_id, str) or not self.error_id.startswith("err-"):
            raise TaskValidationError("error.error_id must start with 'err-'")
        if self.stage not in STAGE_ORDER:
            raise TaskValidationError(f"error.stage unknown: {self.stage!r}")
        if not isinstance(self.attempt, int) or isinstance(self.attempt, bool) or self.attempt < 1:
            raise TaskValidationError("error.attempt must be a positive integer")
        if not isinstance(self.code, str) or not self.code.strip():
            raise TaskValidationError("error.code must be a non-empty string")
        if not isinstance(self.message, str) or not self.message.strip():
            raise TaskValidationError("error.message must be a non-empty string")
        if self.detail_ref is not None and not isinstance(self.detail_ref, str):
            raise TaskValidationError("error.detail_ref must be a string or null")

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_id": self.error_id,
            "stage": self.stage,
            "attempt": self.attempt,
            "code": self.code,
            "message": self.message,
            "detail_ref": self.detail_ref,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ErrorRecord":
        return cls(
            error_id=payload.get("error_id", ""),
            stage=payload.get("stage", ""),
            attempt=int(payload.get("attempt", 0)),
            code=payload.get("code", ""),
            message=payload.get("message", ""),
            detail_ref=payload.get("detail_ref"),
        )


@dataclass
class ApplicabilityReason:
    code: str
    detail: str
    evidence_ref: str | None = None

    def validate(self) -> None:
        if self.code not in APPLICABILITY_CODES:
            raise TaskValidationError(
                f"applicability_reason.code must be one of {list(APPLICABILITY_CODES)}, got {self.code!r}"
            )
        if not isinstance(self.detail, str) or not self.detail.strip():
            raise TaskValidationError("applicability_reason.detail must be a non-empty string")
        if self.evidence_ref is not None and not isinstance(self.evidence_ref, str):
            raise TaskValidationError("applicability_reason.evidence_ref must be a string or null")

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail, "evidence_ref": self.evidence_ref}

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ApplicabilityReason":
        return cls(
            code=payload.get("code", ""),
            detail=payload.get("detail", ""),
            evidence_ref=payload.get("evidence_ref"),
        )


# ----------------------------------------------------------------- attempts
@dataclass
class StageAttempt:
    attempt: int
    status: str
    trace_status: str
    started_at: str
    finished_at: str | None = None
    trace_seq_start: int | None = None
    trace_seq_end: int | None = None
    input_refs: list[str] = field(default_factory=list)
    output_refs: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    error: dict[str, Any] | None = None
    change_id: str | None = None

    def validate(self) -> None:
        if not isinstance(self.attempt, int) or isinstance(self.attempt, bool) or self.attempt < 1:
            raise TaskValidationError("attempt.attempt must be a positive integer")
        if self.status not in STAGE_STATUSES or self.status in ("PENDING",):
            raise TaskValidationError(f"attempt.status invalid: {self.status!r}")
        if self.trace_status not in TRACE_STATUSES:
            raise TaskValidationError(f"attempt.trace_status invalid: {self.trace_status!r}")
        if not self.started_at:
            raise TaskValidationError("attempt.started_at is required")
        if self.status == "RUNNING" and self.finished_at is not None:
            raise TaskValidationError("running attempt must not carry finished_at")
        if self.status != "RUNNING" and not self.finished_at:
            raise TaskValidationError("terminal attempt requires finished_at")
        for name in ("input_refs", "output_refs", "evidence_refs"):
            value = getattr(self, name)
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                raise TaskValidationError(f"attempt.{name} must be a list of strings")
        if self.status in ERROR_REQUIRED_STATUSES:
            if not isinstance(self.error, dict):
                raise TaskValidationError(f"attempt status {self.status} requires an error object")
            if not self.error.get("code") or not self.error.get("message"):
                raise TaskValidationError("attempt.error requires code and message")
        if self.change_id is not None and not isinstance(self.change_id, str):
            raise TaskValidationError("attempt.change_id must be a string or null")

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt,
            "status": self.status,
            "trace_status": self.trace_status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "trace_seq_start": self.trace_seq_start,
            "trace_seq_end": self.trace_seq_end,
            "input_refs": list(self.input_refs),
            "output_refs": list(self.output_refs),
            "evidence_refs": list(self.evidence_refs),
            "error": dict(self.error) if self.error else None,
            "change_id": self.change_id,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "StageAttempt":
        return cls(
            attempt=int(payload.get("attempt", 0)),
            status=payload.get("status", ""),
            trace_status=payload.get("trace_status", ""),
            started_at=payload.get("started_at", ""),
            finished_at=payload.get("finished_at"),
            trace_seq_start=payload.get("trace_seq_start"),
            trace_seq_end=payload.get("trace_seq_end"),
            input_refs=list(payload.get("input_refs") or []),
            output_refs=list(payload.get("output_refs") or []),
            evidence_refs=list(payload.get("evidence_refs") or []),
            error=dict(payload["error"]) if payload.get("error") else None,
            change_id=payload.get("change_id"),
        )


@dataclass
class StageState:
    stage_key: str
    required: bool
    applicable: bool
    status: str
    current_attempt: int = 0
    applicability_reason: ApplicabilityReason | None = None
    attempts: list[StageAttempt] = field(default_factory=list)

    def validate(self) -> None:
        if self.stage_key not in STAGE_ORDER:
            raise TaskValidationError(f"stage_key unknown: {self.stage_key!r}")
        if not isinstance(self.required, bool) or not isinstance(self.applicable, bool):
            raise TaskValidationError("stage.required/applicable must be booleans")
        if self.status not in STAGE_STATUSES:
            raise TaskValidationError(f"stage.status invalid: {self.status!r}")
        if not self.applicable:
            if self.applicability_reason is None:
                raise TaskValidationError(
                    f"stage {self.stage_key} is not applicable but missing applicability_reason"
                )
            self.applicability_reason.validate()
            if self.status not in ("SKIPPED",):
                raise TaskValidationError(
                    f"stage {self.stage_key} is not applicable but status is {self.status!r}"
                )
        elif self.applicability_reason is not None:
            # 允许下游因前置 UNSUPPORTED 而 SKIPPED 并继承同一原因。
            if self.status != "SKIPPED":
                raise TaskValidationError(
                    f"stage {self.stage_key} is applicable but carries applicability_reason outside SKIPPED"
                )
            self.applicability_reason.validate()
        if not isinstance(self.current_attempt, int) or isinstance(self.current_attempt, bool) or self.current_attempt < 0:
            raise TaskValidationError("stage.current_attempt must be a non-negative integer")
        if not isinstance(self.attempts, list):
            raise TaskValidationError("stage.attempts must be a list")
        numbers = [attempt.attempt for attempt in self.attempts]
        if numbers != sorted(numbers) or len(numbers) != len(set(numbers)):
            raise TaskValidationError(f"stage {self.stage_key} attempts must be unique and ascending")
        for attempt in self.attempts:
            attempt.validate()
        if self.attempts:
            last = self.attempts[-1]
            if self.current_attempt != last.attempt:
                raise TaskValidationError(
                    f"stage {self.stage_key} current_attempt {self.current_attempt} != last attempt {last.attempt}"
                )
            if self.status != last.status:
                raise TaskValidationError(
                    f"stage {self.stage_key} status {self.status!r} != last attempt status {last.status!r}"
                )
        else:
            if self.current_attempt not in (0, 1):
                raise TaskValidationError(
                    f"stage {self.stage_key} without attempts must have current_attempt 0 or 1"
                )
            if self.status == "RUNNING":
                raise TaskValidationError(
                    f"stage {self.stage_key} cannot be RUNNING without an attempt record"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_key": self.stage_key,
            "required": self.required,
            "applicable": self.applicable,
            "applicability_reason": (
                self.applicability_reason.to_dict() if self.applicability_reason else None
            ),
            "status": self.status,
            "current_attempt": self.current_attempt,
            "attempts": [attempt.to_dict() for attempt in self.attempts],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "StageState":
        reason = payload.get("applicability_reason")
        return cls(
            stage_key=payload.get("stage_key", ""),
            required=bool(payload.get("required", False)),
            applicable=bool(payload.get("applicable", True)),
            status=payload.get("status", ""),
            current_attempt=int(payload.get("current_attempt", 0)),
            applicability_reason=ApplicabilityReason.from_dict(reason) if reason else None,
            attempts=[StageAttempt.from_dict(item) for item in payload.get("attempts") or []],
        )

    @property
    def last_attempt(self) -> StageAttempt | None:
        return self.attempts[-1] if self.attempts else None


# ----------------------------------------------------------------- artifacts
@dataclass
class ArtifactRef:
    artifact_id: str
    kind: str
    path: str
    sha256: str
    bytes: int
    produced_by_stage: str
    attempt: int
    path_basis: str = "design_root_relative"
    external_locator: dict[str, Any] | None = None

    def validate(self) -> None:
        if not isinstance(self.artifact_id, str) or not self.artifact_id:
            raise TaskValidationError("artifact.artifact_id must be a non-empty string")
        if self.kind not in ARTIFACT_KINDS:
            raise TaskValidationError(f"artifact.kind invalid: {self.kind!r}")
        if self.path_basis != "design_root_relative":
            raise TaskValidationError("artifact.path_basis must be 'design_root_relative'")
        path = str(self.path)
        if not path or path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:[\\/]", path):
            raise TaskValidationError(f"artifact.path must be design_root relative: {path!r}")
        if ".." in path.replace("\\", "/").split("/"):
            raise TaskValidationError(f"artifact.path must not escape design_root: {path!r}")
        if not SHA256_RE.match(str(self.sha256)):
            raise TaskValidationError("artifact.sha256 must be 64 lowercase hex chars")
        if not isinstance(self.bytes, int) or isinstance(self.bytes, bool) or self.bytes < 0:
            raise TaskValidationError("artifact.bytes must be a non-negative integer")
        if self.produced_by_stage not in STAGE_ORDER:
            raise TaskValidationError(f"artifact.produced_by_stage invalid: {self.produced_by_stage!r}")
        if not isinstance(self.attempt, int) or isinstance(self.attempt, bool) or self.attempt < 1:
            raise TaskValidationError("artifact.attempt must be a positive integer")
        prefix = f"{self.produced_by_stage.lower()}-{self.attempt}-{self.kind}-"
        if not self.artifact_id.startswith(prefix):
            raise TaskValidationError(
                f"artifact.artifact_id must start with {prefix!r}, got {self.artifact_id!r}"
            )
        if self.external_locator is not None and not isinstance(self.external_locator, dict):
            raise TaskValidationError("artifact.external_locator must be an object or null")

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "kind": self.kind,
            "path": self.path,
            "path_basis": self.path_basis,
            "sha256": self.sha256,
            "bytes": self.bytes,
            "produced_by_stage": self.produced_by_stage,
            "attempt": self.attempt,
            "external_locator": dict(self.external_locator) if self.external_locator else None,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ArtifactRef":
        return cls(
            artifact_id=payload.get("artifact_id", ""),
            kind=payload.get("kind", ""),
            path=payload.get("path", ""),
            sha256=payload.get("sha256", ""),
            bytes=int(payload.get("bytes", 0)),
            produced_by_stage=payload.get("produced_by_stage", ""),
            attempt=int(payload.get("attempt", 0)),
            path_basis=payload.get("path_basis", "design_root_relative"),
            external_locator=payload.get("external_locator"),
        )


@dataclass
class TraceInfo:
    path: str = TRACE_FILENAME
    status: str = "NOT_STARTED"
    events_written: int = 0
    last_seq: int = 0

    def validate(self) -> None:
        if self.path != TRACE_FILENAME:
            raise TaskValidationError(f"trace.path must be {TRACE_FILENAME!r}")
        if self.status not in TRACE_STATUSES:
            raise TaskValidationError(f"trace.status invalid: {self.status!r}")
        if not isinstance(self.events_written, int) or self.events_written < 0:
            raise TaskValidationError("trace.events_written must be a non-negative integer")
        if not isinstance(self.last_seq, int) or self.last_seq < 0:
            raise TaskValidationError("trace.last_seq must be a non-negative integer")

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "status": self.status,
            "events_written": self.events_written,
            "last_seq": self.last_seq,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TraceInfo":
        return cls(
            path=payload.get("path", TRACE_FILENAME),
            status=payload.get("status", "NOT_STARTED"),
            events_written=int(payload.get("events_written", 0)),
            last_seq=int(payload.get("last_seq", 0)),
        )


# --------------------------------------------------------------- DesignTask
@dataclass
class DesignTask:
    design_id: str
    task_type: str
    created_at: str
    updated_at: str
    requirement: RequirementSpec
    preferences: PreferenceSpec
    stages: list[StageState]
    overall_status: str = "CREATED"
    current_stage: str | None = None
    artifacts: list[ArtifactRef] = field(default_factory=list)
    errors: list[ErrorRecord] = field(default_factory=list)
    revision: int = 1
    trace: TraceInfo = field(default_factory=TraceInfo)
    schema_version: str = SCHEMA_VERSION
    contract_version: str = CONTRACT_VERSION
    capability_matrix_version: str = CAPABILITY_MATRIX_VERSION

    # -- 构造 ---------------------------------------------------------
    @classmethod
    def new(
        cls,
        requirement_text: str,
        *,
        task_type: str = "NEW_DESIGN",
        weights: dict[str, float] | None = None,
        profile: str = "balanced",
        source: str = "preset",
        capability: dict[str, dict[str, Any]] | None = None,
        design_id: str | None = None,
        now: str | None = None,
    ) -> "DesignTask":
        if task_type not in TASK_TYPES:
            raise TaskValidationError(f"task_type must be one of {list(TASK_TYPES)}")
        timestamp = now or utc_now()
        task = cls(
            design_id=design_id or new_design_id(),
            task_type=task_type,
            created_at=timestamp,
            updated_at=timestamp,
            requirement=RequirementSpec.create(requirement_text),
            preferences=PreferenceSpec.create(weights, profile=profile, source=source),
            stages=build_stage_states(task_type, capability),
        )
        task.overall_status = "CREATED"
        task.validate()
        return task

    def touch(self, now: str | None = None) -> None:
        self.updated_at = now or utc_now()

    def stage(self, stage_key: str) -> StageState:
        for stage in self.stages:
            if stage.stage_key == stage_key:
                return stage
        raise KeyError(stage_key)

    def artifact(self, artifact_id: str) -> ArtifactRef:
        for item in self.artifacts:
            if item.artifact_id == artifact_id:
                return item
        raise KeyError(artifact_id)

    # -- 校验 ---------------------------------------------------------
    def validate(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise TaskValidationError(f"schema_version must be {SCHEMA_VERSION!r}")
        if self.contract_version != CONTRACT_VERSION:
            raise TaskValidationError(f"contract_version must be {CONTRACT_VERSION!r}")
        if not isinstance(self.capability_matrix_version, str) or not self.capability_matrix_version:
            raise TaskValidationError("capability_matrix_version must be a non-empty string")
        if not DESIGN_ID_RE.match(str(self.design_id)):
            raise TaskValidationError("design_id must be 'd-' followed by 32 lowercase hex chars")
        if self.task_type not in TASK_TYPES:
            raise TaskValidationError(f"task_type must be one of {list(TASK_TYPES)}")
        if not self.created_at or not self.updated_at:
            raise TaskValidationError("created_at/updated_at are required")
        self.requirement.validate()
        self.preferences.validate()
        if self.overall_status not in TASK_STATUSES:
            raise TaskValidationError(f"overall_status invalid: {self.overall_status!r}")
        if self.current_stage is not None and self.current_stage not in STAGE_ORDER:
            raise TaskValidationError(f"current_stage invalid: {self.current_stage!r}")
        if not isinstance(self.revision, int) or isinstance(self.revision, bool) or self.revision < 1:
            raise TaskValidationError("revision must be a positive integer")

        if len(self.stages) != len(STAGE_ORDER):
            raise TaskValidationError("stages must contain exactly the 10 fixed stages")
        if tuple(stage.stage_key for stage in self.stages) != STAGE_ORDER:
            raise TaskValidationError("stages must follow the fixed order")
        for stage in self.stages:
            stage.validate()

        modification = self.stage("MODIFICATION")
        if self.task_type == "NEW_DESIGN":
            for stage in self.stages[:-1]:
                if not stage.required:
                    raise TaskValidationError(
                        f"NEW_DESIGN stage {stage.stage_key} must be required"
                    )
            if modification.required:
                raise TaskValidationError("NEW_DESIGN MODIFICATION must be required=false")
            if modification.applicable:
                raise TaskValidationError("NEW_DESIGN MODIFICATION must be applicable=false")
        else:
            if not modification.required:
                raise TaskValidationError("MODIFY_DESIGN MODIFICATION must be required=true")
            if not modification.applicable:
                raise TaskValidationError("MODIFY_DESIGN MODIFICATION must be applicable=true")

        ids: set[str] = set()
        paths: set[str] = set()
        for artifact in self.artifacts:
            artifact.validate()
            if artifact.artifact_id in ids:
                raise TaskValidationError(f"duplicate artifact_id: {artifact.artifact_id}")
            if artifact.path in paths:
                raise TaskValidationError(f"duplicate artifact path: {artifact.path}")
            ids.add(artifact.artifact_id)
            paths.add(artifact.path)

        error_ids: set[str] = set()
        for error in self.errors:
            error.validate()
            if error.error_id in error_ids:
                raise TaskValidationError(f"duplicate error_id: {error.error_id}")
            error_ids.add(error.error_id)

        self.trace.validate()

        required = [stage for stage in self.stages if stage.required]
        if self.overall_status == "PASS" and any(stage.status != "PASS" for stage in required):
            raise TaskValidationError("overall_status PASS requires every required stage PASS")
        if self.overall_status in FAILED_STATUSES and not any(
            stage.status == self.overall_status for stage in required
        ):
            raise TaskValidationError(
                f"overall_status {self.overall_status} requires a required stage with the same status"
            )
        if self.overall_status == "UNSUPPORTED" and not any(
            (not stage.applicable) or stage.status == "UNSUPPORTED" for stage in required
        ):
            raise TaskValidationError(
                "overall_status UNSUPPORTED requires a required stage not applicable or UNSUPPORTED"
            )

    # -- 序列化 -------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "contract_version": self.contract_version,
            "capability_matrix_version": self.capability_matrix_version,
            "design_id": self.design_id,
            "task_type": self.task_type,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "requirement": self.requirement.to_dict(),
            "preferences": self.preferences.to_dict(),
            "overall_status": self.overall_status,
            "current_stage": self.current_stage,
            "stages": [stage.to_dict() for stage in self.stages],
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "errors": [error.to_dict() for error in self.errors],
            "revision": self.revision,
            "trace": self.trace.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DesignTask":
        if not isinstance(payload, dict):
            raise TaskValidationError("task.json must be a JSON object")
        required_fields = (
            "schema_version",
            "contract_version",
            "capability_matrix_version",
            "design_id",
            "task_type",
            "created_at",
            "updated_at",
            "requirement",
            "preferences",
            "overall_status",
            "current_stage",
            "stages",
            "artifacts",
            "errors",
            "revision",
            "trace",
        )
        missing = [name for name in required_fields if name not in payload]
        if missing:
            raise TaskValidationError(f"task.json missing required fields: {missing}")
        task = cls(
            design_id=payload.get("design_id", ""),
            task_type=payload.get("task_type", ""),
            created_at=payload.get("created_at", ""),
            updated_at=payload.get("updated_at", ""),
            requirement=RequirementSpec.from_dict(payload.get("requirement") or {}),
            preferences=PreferenceSpec.from_dict(payload.get("preferences") or {}),
            stages=[StageState.from_dict(item) for item in payload.get("stages") or []],
            overall_status=payload.get("overall_status", ""),
            current_stage=payload.get("current_stage"),
            artifacts=[ArtifactRef.from_dict(item) for item in payload.get("artifacts") or []],
            errors=[ErrorRecord.from_dict(item) for item in payload.get("errors") or []],
            revision=int(payload.get("revision", 0)),
            trace=TraceInfo.from_dict(payload.get("trace") or {}),
            schema_version=payload.get("schema_version", ""),
            contract_version=payload.get("contract_version", ""),
            capability_matrix_version=payload.get("capability_matrix_version", ""),
        )
        task.validate()
        return task


# ------------------------------------------------------------ 阶段状态解析
def build_stage_states(
    task_type: str,
    capability: dict[str, dict[str, Any]] | None = None,
) -> list[StageState]:
    """按任务类型与能力矩阵构建固定顺序的阶段状态。"""
    if task_type not in TASK_TYPES:
        raise TaskValidationError(f"task_type must be one of {list(TASK_TYPES)}")
    capability = capability or {}
    stages: list[StageState] = []
    for stage_key in STAGE_ORDER:
        override = capability.get(stage_key) or {}
        if stage_key == "MODIFICATION":
            required = task_type == "MODIFY_DESIGN"
            applicable = required
            if not applicable:
                stages.append(
                    StageState(
                        stage_key=stage_key,
                        required=False,
                        applicable=False,
                        status="SKIPPED",
                        current_attempt=0,
                        applicability_reason=ApplicabilityReason(
                            code="OUT_OF_VERIFIED_SCOPE",
                            detail="NEW_DESIGN 不包含修改阶段",
                        ),
                    )
                )
                continue
            stages.append(StageState(stage_key=stage_key, required=True, applicable=True, status="PENDING"))
            continue

        required = bool(override.get("required", True))
        applicable = bool(override.get("applicable", True))
        if applicable:
            stages.append(
                StageState(
                    stage_key=stage_key,
                    required=required,
                    applicable=True,
                    status="PENDING",
                )
            )
            continue
        raw_reason = override.get("reason")
        if isinstance(raw_reason, ApplicabilityReason):
            reason = raw_reason
        elif isinstance(raw_reason, dict):
            reason = ApplicabilityReason.from_dict(raw_reason)
        else:
            raise TaskValidationError(
                f"capability override for {stage_key} must supply reason when applicable=false"
            )
        reason.validate()
        stages.append(
            StageState(
                stage_key=stage_key,
                required=required,
                applicable=False,
                status="SKIPPED",
                applicability_reason=reason,
            )
        )
    return stages


def resolve_overall_status(stages: list[StageState]) -> str:
    """按契约第 4.1 节传播任务状态。"""
    required = [stage for stage in stages if stage.required]
    if not required:
        return "PASS"
    for stage in required:
        if stage.status in FAILED_STATUSES:
            return stage.status
    for stage in required:
        if stage.status == "UNSUPPORTED":
            return "UNSUPPORTED"
    for stage in required:
        if stage.status != "PASS":
            if stage.status in ("NEEDS_INPUT", "BLOCKED"):
                return stage.status
            if stage.status in ("PENDING", "RUNNING"):
                if all(item.status == "PENDING" for item in required):
                    return "CREATED"
                return "RUNNING"
            if stage.status == "SKIPPED":
                return "UNSUPPORTED"
    return "PASS"


__all__ = [
    "APPLICABILITY_CODES",
    "ARTIFACT_KINDS",
    "ArtifactRef",
    "ApplicabilityReason",
    "CAPABILITY_MATRIX_VERSION",
    "CONTRACT_VERSION",
    "DesignTask",
    "ERROR_REQUIRED_STATUSES",
    "ErrorRecord",
    "FAILED_STATUSES",
    "PreferenceSpec",
    "RequirementSpec",
    "RETRYABLE_STATUSES",
    "SCHEMA_VERSION",
    "STAGE_ARTIFACT_KIND",
    "STAGE_ORDER",
    "STAGE_STATUSES",
    "StageAttempt",
    "StageState",
    "TARGET_DIMENSIONS",
    "TASK_STATUSES",
    "TASK_TYPES",
    "TERMINAL_TASK_STATUSES",
    "TRACE_FILENAME",
    "TRACE_STATUS_BY_OUTCOME",
    "TaskValidationError",
    "TraceInfo",
    "balanced_weights",
    "build_stage_states",
    "canonical_json",
    "new_design_id",
    "preferences_hash",
    "resolve_overall_status",
    "sha256_text",
    "trace_status_for",
    "utc_now",
    "validate_weights",
]
