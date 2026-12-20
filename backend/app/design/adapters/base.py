"""P0 编排适配器协议。

适配器只负责把既有 M4 引擎的结果翻译成 P0 阶段结果；不得写 Trace、
不得直接写 ``task.json``，也不得复制一套引擎实现。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol, runtime_checkable

from ..models import (
    ArtifactRef,
    DesignTask,
    FAILED_STATUSES,
    STAGE_ORDER,
    STAGE_STATUSES,
    TaskValidationError,
)


@dataclass
class StageContext:
    """阶段执行上下文（只读快照 + 引用，不内联大对象）。"""

    task: DesignTask
    stage_key: str
    attempt: int
    input_refs: list[str]
    prior_artifacts: list[ArtifactRef]
    supplied_input: dict[str, Any]
    design_dir: Path
    store: Any

    @property
    def requirement_text(self) -> str:
        return self.task.requirement.text

    @property
    def weights(self) -> dict[str, float]:
        return dict(self.task.preferences.weights)


@dataclass
class StageOutcome:
    """一个阶段的精确结果。``status`` 使用 P0 阶段状态枚举。"""

    status: str
    outputs: Any = None
    error: dict[str, Any] | None = None
    evidence_refs: list[str] = field(default_factory=list)
    change_id: str | None = None

    @classmethod
    def passed(cls, outputs: Any = None) -> "StageOutcome":
        return cls(status="PASS", outputs=outputs)

    @classmethod
    def failed(cls, status: str, code: str, message: str, *, detail_ref: str | None = None) -> "StageOutcome":
        return cls(status=status, error={"code": code, "message": message, "detail_ref": detail_ref})

    @classmethod
    def needs_input(cls, code: str, message: str, *, detail_ref: str | None = None) -> "StageOutcome":
        return cls(status="NEEDS_INPUT", error={"code": code, "message": message, "detail_ref": detail_ref})

    @classmethod
    def blocked(cls, code: str, message: str, *, detail_ref: str | None = None) -> "StageOutcome":
        return cls(status="BLOCKED", error={"code": code, "message": message, "detail_ref": detail_ref})

    def validate(self) -> None:
        if self.status not in STAGE_STATUSES or self.status in ("PENDING", "RUNNING"):
            raise TaskValidationError(f"adapter returned invalid stage status: {self.status!r}")
        if self.status in FAILED_STATUSES or self.status in ("NEEDS_INPUT", "BLOCKED", "UNSUPPORTED"):
            if not isinstance(self.error, dict):
                raise TaskValidationError(f"stage outcome {self.status} requires error")
            if not self.error.get("code") or not self.error.get("message"):
                raise TaskValidationError(f"stage outcome {self.status} error requires code and message")
        elif self.error:
            raise TaskValidationError(f"stage outcome {self.status} must not carry an error")
        if self.evidence_refs and not all(isinstance(item, str) for item in self.evidence_refs):
            raise TaskValidationError("evidence_refs must be a list of artifact ids")


def normalize_outcome(value: Any) -> StageOutcome:
    """把适配器的返回值统一成 ``StageOutcome``。"""
    if isinstance(value, StageOutcome):
        return value
    if isinstance(value, str):
        return StageOutcome(status=value)
    if isinstance(value, dict):
        status = value.get("status")
        if not status:
            raise TaskValidationError("adapter dict outcome requires 'status'")
        outputs = value.get("outputs", value.get("data"))
        return StageOutcome(
            status=str(status),
            outputs=outputs,
            error=value.get("error"),
            evidence_refs=list(value.get("evidence_refs") or []),
            change_id=value.get("change_id"),
        )
    raise TaskValidationError(
        f"adapter must return StageOutcome/str/dict, got {type(value).__name__}"
    )


@runtime_checkable
class StageAdapter(Protocol):
    stage_key: str

    def run(self, context: StageContext) -> StageOutcome | dict[str, Any] | str:  # pragma: no cover
        ...


class CallableAdapter:
    """把函数包装成阶段适配器，便于测试与薄封装。"""

    def __init__(self, stage_key: str, worker: Callable[[StageContext], Any]):
        if stage_key not in STAGE_ORDER:
            raise TaskValidationError(f"unknown stage_key for adapter: {stage_key!r}")
        self.stage_key = stage_key
        self.worker = worker

    def run(self, context: StageContext) -> StageOutcome:
        return normalize_outcome(self.worker(context))


__all__ = [
    "CallableAdapter",
    "StageAdapter",
    "StageContext",
    "StageOutcome",
    "normalize_outcome",
]
