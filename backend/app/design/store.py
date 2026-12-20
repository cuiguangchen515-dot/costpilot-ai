"""P0.1 设计任务持久化：原子写、单任务单写入者、产物登记。

依据 ``docs/p0_1_trace_contract.md`` 第 6 节：

- 目录 ``<root>/<design_id>/{task.json, execution_trace.jsonl, artifacts/...}``；
- ``task.json`` 使用临时文件 + ``os.replace`` 原子替换；
- 单任务单写入者：进程内 RLock + ``task.lock`` 文件；
- 产物 append-only，同一路径 SHA256 不同即 ``ArtifactConflict``；
- ``applicable`` 只能在 revision 1 且该阶段尚未执行时设置。

本模块不写 Trace；Trace 由 ``TraceRecorder`` 负责。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator

from .models import (
    APPLICABILITY_CODES,
    ARTIFACT_KINDS,
    ArtifactRef,
    ApplicabilityReason,
    DesignTask,
    ERROR_REQUIRED_STATUSES,
    ErrorRecord,
    FAILED_STATUSES,
    RETRYABLE_STATUSES,
    STAGE_ORDER,
    STAGE_STATUSES,
    StageAttempt,
    TaskValidationError,
    TraceInfo,
    resolve_overall_status,
    trace_status_for,
    utc_now,
)


# ------------------------------------------------------------------ 异常
class DesignError(RuntimeError):
    """P0 设计任务的通用错误。"""


class DesignNotFound(DesignError):
    pass


class DependencyNotMet(DesignError):
    pass


class StageOrderViolation(DesignError):
    pass


class StageAlreadyRunning(DesignError):
    pass


class StageTerminal(DesignError):
    pass


class StageNotApplicable(DesignError):
    pass


class ArtifactConflict(DesignError):
    pass


class ApplicabilityLocked(DesignError):
    pass


# -------------------------------------------------------------- 锁与原子写
_LOCKS_GUARD = threading.Lock()
_PROCESS_LOCKS: dict[str, threading.RLock] = {}


def _process_lock(key: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _PROCESS_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PROCESS_LOCKS[key] = lock
        return lock


def _ensure_lock_byte(handle: Any) -> None:
    handle.seek(0, os.SEEK_END)
    if handle.tell() == 0:
        handle.write(b"\0")
        handle.flush()


def _acquire_file_lock(handle: Any) -> None:
    _ensure_lock_byte(handle)
    if os.name == "nt":  # pragma: no cover - Windows 专用
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)


def _release_file_lock(handle: Any) -> None:
    if os.name == "nt":  # pragma: no cover - Windows 专用
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def default_design_root() -> Path:
    override = os.environ.get("COSTPILOT_DESIGN_DIR")
    if override:
        return Path(override)
    # backend/app/design/store.py -> repo root
    return Path(__file__).resolve().parents[3] / "data" / "designs"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


# ------------------------------------------------------------------- Store
class DesignStore:
    """设计任务目录的唯一写入入口。"""

    def __init__(self, root: Path | str | None = None, *, fsync: bool = False):
        self.root = Path(root) if root is not None else default_design_root()
        self.fsync = fsync
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------- 路径
    def design_dir(self, design_id: str) -> Path:
        if not isinstance(design_id, str) or not design_id.startswith("d-"):
            raise DesignNotFound(f"invalid design_id: {design_id!r}")
        return self.root / design_id

    def task_path(self, design_id: str) -> Path:
        return self.design_dir(design_id) / "task.json"

    def trace_path(self, design_id: str) -> Path:
        return self.design_dir(design_id) / "execution_trace.jsonl"

    def artifacts_dir(self, design_id: str) -> Path:
        return self.design_dir(design_id) / "artifacts"

    # ---------------------------------------------------------- 锁
    @contextlib.contextmanager
    def _root_lock(self) -> Iterator[None]:
        lock = _process_lock(f"{self.root.resolve()}::root")
        with lock:
            self.root.mkdir(parents=True, exist_ok=True)
            handle = (self.root / ".store.lock").open("a+b")
            try:
                _acquire_file_lock(handle)
                yield
            finally:
                _release_file_lock(handle)
                handle.close()

    @contextlib.contextmanager
    def task_lock(self, design_id: str) -> Iterator[None]:
        directory = self.design_dir(design_id)
        directory.mkdir(parents=True, exist_ok=True)
        lock = _process_lock(f"{self.root.resolve()}::{design_id}")
        with lock:
            handle = (directory / "task.lock").open("a+b")
            try:
                _acquire_file_lock(handle)
                yield
            finally:
                _release_file_lock(handle)
                handle.close()

    # ---------------------------------------------------------- 原子写
    def _atomic_write_bytes(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}-{uuid.uuid4().hex}")
        with tmp.open("wb") as handle:
            handle.write(data)
            handle.flush()
            if self.fsync:
                os.fsync(handle.fileno())
        # Windows 上目标文件可能被并发读取短暂占用；原子替换需要重试，
        # 否则会出现 WinError 5。重试不改变原子性与最终内容。
        for attempt in range(40):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.05)

    def _save_task_locked(self, task: DesignTask) -> None:
        task.validate()
        self._atomic_write_bytes(self.task_path(task.design_id), _json_bytes(task.to_dict()))

    def _load_locked(self, design_id: str) -> DesignTask:
        path = self.task_path(design_id)
        if not path.exists():
            raise DesignNotFound(f"design task not found: {design_id}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return DesignTask.from_dict(payload)

    # ---------------------------------------------------------- 创建/读取
    def create_task(
        self,
        requirement_text: str,
        *,
        task_type: str = "NEW_DESIGN",
        weights: dict[str, float] | None = None,
        profile: str = "balanced",
        source: str = "preset",
        capability: dict[str, dict[str, Any]] | None = None,
        design_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> DesignTask:
        with self._root_lock():
            if idempotency_key:
                existing = self._lookup_idempotency_locked(idempotency_key)
                if existing:
                    return self._load_locked(existing)
            task = DesignTask.new(
                requirement_text,
                task_type=task_type,
                weights=weights,
                profile=profile,
                source=source,
                capability=capability,
                design_id=design_id,
            )
            directory = self.design_dir(task.design_id)
            if directory.exists() and (directory / "task.json").exists():
                raise DesignError(f"design_id already exists: {task.design_id}")
            directory.mkdir(parents=True, exist_ok=True)
            self._save_task_locked(task)
            if idempotency_key:
                self._set_idempotency_locked(idempotency_key, task.design_id)
            return task

    def load_task(self, design_id: str) -> DesignTask:
        if not self.task_path(design_id).exists():
            raise DesignNotFound(f"design task not found: {design_id}")
        # 与写入共用任务锁，避免 Windows 上读取句柄与 os.replace 冲突。
        with self.task_lock(design_id):
            return self._load_locked(design_id)

    def save_task(self, task: DesignTask) -> None:
        with self.task_lock(task.design_id):
            task.touch()
            self._save_task_locked(task)

    def list_tasks(self) -> list[str]:
        return sorted(
            path.name
            for path in self.root.iterdir()
            if path.is_dir() and (path / "task.json").exists()
        )

    # ---------------------------------------------------------- 幂等
    def _idempotency_path(self) -> Path:
        return self.root / "_idempotency.json"

    def _idempotency_key(self, key: str) -> str:
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    def _lookup_idempotency_locked(self, key: str) -> str | None:
        path = self._idempotency_path()
        if not path.exists():
            return None
        mapping = json.loads(path.read_text(encoding="utf-8"))
        design_id = mapping.get(self._idempotency_key(key))
        if design_id and (self.design_dir(design_id) / "task.json").exists():
            return design_id
        return None

    def _set_idempotency_locked(self, key: str, design_id: str) -> None:
        path = self._idempotency_path()
        mapping = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        mapping[self._idempotency_key(key)] = design_id
        self._atomic_write_bytes(path, _json_bytes(mapping))

    def lookup_idempotency(self, key: str) -> str | None:
        with self._root_lock():
            return self._lookup_idempotency_locked(key)

    # ---------------------------------------------------------- 阶段开始
    def begin_stage(
        self,
        design_id: str,
        stage_key: str,
        *,
        attempt: int | None = None,
        input_refs: list[str] | None = None,
        change_id: str | None = None,
    ) -> DesignTask:
        if stage_key not in STAGE_ORDER:
            raise StageOrderViolation(f"unknown stage_key: {stage_key!r}")
        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            stage = task.stage(stage_key)
            if not stage.applicable:
                raise StageNotApplicable(f"stage {stage_key} is not applicable")
            running = [item.stage_key for item in task.stages if item.status == "RUNNING"]
            if running:
                if stage_key in running:
                    raise StageAlreadyRunning(f"stage {stage_key} is already RUNNING")
                raise StageAlreadyRunning(f"another stage is RUNNING: {running}")

            index = STAGE_ORDER.index(stage_key)
            for previous in task.stages[:index]:
                if previous.required and previous.status != "PASS":
                    raise DependencyNotMet(
                        f"stage {stage_key} requires {previous.stage_key} PASS, got {previous.status}"
                    )
            for later in task.stages[index + 1 :]:
                if later.status not in ("PENDING", "SKIPPED"):
                    raise StageOrderViolation(
                        f"stage {later.stage_key} already reached {later.status}; cannot start {stage_key}"
                    )

            if stage.status in FAILED_STATUSES or stage.status in ("UNSUPPORTED",):
                raise StageTerminal(f"stage {stage_key} is terminal: {stage.status}")
            if stage.status not in ("PENDING",) and stage.status not in RETRYABLE_STATUSES:
                raise StageTerminal(f"stage {stage_key} cannot start from {stage.status}")

            expected = stage.attempts[-1].attempt + 1 if stage.attempts else 1
            if attempt is not None and attempt != expected:
                raise DesignError(f"stage {stage_key} attempt must be {expected}, got {attempt}")

            now = utc_now()
            stage.attempts.append(
                StageAttempt(
                    attempt=expected,
                    status="RUNNING",
                    trace_status="RUNNING",
                    started_at=now,
                    input_refs=list(input_refs or []),
                    change_id=change_id,
                )
            )
            stage.status = "RUNNING"
            stage.current_attempt = expected
            task.current_stage = stage_key
            task.overall_status = "RUNNING"
            task.touch(now)
            self._save_task_locked(task)
            return task

    # ---------------------------------------------------------- 阶段结束
    def finish_stage(
        self,
        design_id: str,
        stage_key: str,
        attempt: int,
        status: str,
        *,
        trace_status: str | None = None,
        trace_seq_start: int | None = None,
        trace_seq_end: int | None = None,
        input_refs: list[str] | None = None,
        output_refs: list[str] | None = None,
        evidence_refs: list[str] | None = None,
        error: dict[str, Any] | None = None,
        change_id: str | None = None,
        trace_file_status: str | None = None,
        trace_events_written: int | None = None,
        trace_last_seq: int | None = None,
    ) -> DesignTask:
        if status not in STAGE_STATUSES or status in ("PENDING", "RUNNING"):
            raise TaskValidationError(f"invalid terminal stage status: {status!r}")
        if status in ERROR_REQUIRED_STATUSES:
            if not isinstance(error, dict) or not error.get("code") or not error.get("message"):
                raise TaskValidationError(f"stage status {status} requires error code and message")
        if status == "PASS" and error:
            raise TaskValidationError("PASS stage must not carry an error record")

        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            stage = task.stage(stage_key)
            if stage.current_attempt != attempt or not stage.attempts:
                raise DesignError(
                    f"stage {stage_key} current attempt is {stage.current_attempt}, not {attempt}"
                )
            record = stage.attempts[-1]
            if record.attempt != attempt:
                raise DesignError("attempt mismatch on finish_stage")
            if record.status != "RUNNING" or record.finished_at is not None:
                raise DesignError(f"attempt {attempt} of {stage_key} is already finished")

            record.status = status
            record.finished_at = utc_now()
            record.trace_status = trace_status or trace_status_for(status)
            record.trace_seq_start = trace_seq_start
            record.trace_seq_end = trace_seq_end
            if input_refs is not None:
                record.input_refs = list(input_refs)
            if output_refs is not None:
                record.output_refs = list(output_refs)
            if evidence_refs is not None:
                record.evidence_refs = list(evidence_refs)
            if change_id is not None:
                record.change_id = change_id
            if error:
                record.error = {
                    "code": error.get("code", ""),
                    "message": error.get("message", ""),
                    "detail_ref": error.get("detail_ref"),
                }
            else:
                record.error = None

            stage.status = status
            stage.current_attempt = attempt
            if error:
                task.errors.append(
                    ErrorRecord(
                        error_id=f"err-{len(task.errors) + 1:04d}",
                        stage=stage_key,
                        attempt=attempt,
                        code=str(error.get("code", "")),
                        message=str(error.get("message", "")),
                        detail_ref=error.get("detail_ref"),
                    )
                )
            task.current_stage = None
            task.overall_status = resolve_overall_status(task.stages)
            task.trace = TraceInfo(
                status=trace_file_status or task.trace.status,
                events_written=(
                    trace_events_written
                    if trace_events_written is not None
                    else task.trace.events_written
                ),
                last_seq=trace_last_seq if trace_last_seq is not None else task.trace.last_seq,
            )
            task.touch()
            self._save_task_locked(task)
            return task

    # ---------------------------------------------------------- 产物
    def add_artifact(
        self,
        design_id: str,
        *,
        stage: str,
        attempt: int,
        kind: str,
        content: Any,
        filename: str | None = None,
        external_locator: dict[str, Any] | None = None,
    ) -> ArtifactRef:
        if stage not in STAGE_ORDER:
            raise DesignError(f"unknown stage for artifact: {stage!r}")
        if kind not in ARTIFACT_KINDS:
            raise DesignError(f"unknown artifact kind: {kind!r}")
        if isinstance(content, (dict, list)):
            data = _json_bytes(content)
            default_name = f"{kind}.json"
        elif isinstance(content, str):
            data = content.encode("utf-8")
            default_name = f"{kind}.json"
        elif isinstance(content, bytes):
            data = content
            default_name = f"{kind}.bin"
        else:
            raise TypeError(f"artifact content must be dict/list/str/bytes, got {type(content).__name__}")

        name = filename or default_name
        if "/" in name or "\\" in name or name in ("", ".", ".."):
            raise DesignError("artifact filename must be a flat file name")
        relative = f"artifacts/{stage}/{attempt}/{name}"
        digest = sha256_bytes(data)
        size = len(data)

        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            existing = next((item for item in task.artifacts if item.path == relative), None)
            if existing is not None:
                if existing.sha256 != digest:
                    raise ArtifactConflict(
                        f"artifact {relative} already exists with sha256 {existing.sha256}, got {digest}"
                    )
                return existing

            stage_state = task.stage(stage)
            if not any(item.attempt == attempt for item in stage_state.attempts):
                raise DesignError(f"stage {stage} has no attempt {attempt}")

            index = (
                sum(
                    1
                    for item in task.artifacts
                    if item.produced_by_stage == stage
                    and item.attempt == attempt
                    and item.kind == kind
                )
                + 1
            )
            artifact_id = f"{stage.lower()}-{attempt}-{kind}-{index}"
            target = self.design_dir(design_id) / relative
            if target.exists():
                if sha256_file(target) != digest:
                    raise ArtifactConflict(
                        f"artifact file {relative} exists on disk with a different sha256"
                    )
            else:
                self._atomic_write_bytes(target, data)

            ref = ArtifactRef(
                artifact_id=artifact_id,
                kind=kind,
                path=relative,
                sha256=digest,
                bytes=size,
                produced_by_stage=stage,
                attempt=attempt,
                external_locator=dict(external_locator) if external_locator else None,
            )
            ref.validate()
            task.artifacts.append(ref)
            task.touch()
            self._save_task_locked(task)
            return ref

    def verify_artifact(self, design_id: str, artifact_id: str) -> bool:
        task = self.load_task(design_id)
        ref = task.artifact(artifact_id)
        path = self.design_dir(design_id) / ref.path
        return path.exists() and sha256_file(path) == ref.sha256

    # ------------------------------------------------------- applicable
    def set_applicability(
        self,
        design_id: str,
        stage_key: str,
        applicable: bool,
        *,
        reason: dict[str, Any] | ApplicabilityReason | None = None,
    ) -> DesignTask:
        if stage_key not in STAGE_ORDER:
            raise StageOrderViolation(f"unknown stage_key: {stage_key!r}")
        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            if task.revision != 1:
                raise ApplicabilityLocked("applicable can only be set on revision 1")
            stage = task.stage(stage_key)
            if stage.attempts or stage.status not in ("PENDING", "SKIPPED"):
                raise ApplicabilityLocked(
                    f"stage {stage_key} already has execution history; applicable is frozen"
                )
            if stage_key == "MODIFICATION" and task.task_type == "NEW_DESIGN":
                raise ApplicabilityLocked("NEW_DESIGN MODIFICATION must stay not applicable")
            if applicable:
                stage.applicable = True
                stage.applicability_reason = None
                stage.status = "PENDING"
            else:
                if isinstance(reason, ApplicabilityReason):
                    parsed = reason
                elif isinstance(reason, dict):
                    parsed = ApplicabilityReason.from_dict(reason)
                else:
                    raise TaskValidationError("applicable=false requires a reason {code,detail}")
                if parsed.code not in APPLICABILITY_CODES:
                    raise TaskValidationError(
                        f"applicability code must be one of {list(APPLICABILITY_CODES)}"
                    )
                parsed.validate()
                stage.applicable = False
                stage.applicability_reason = parsed
                stage.status = "SKIPPED"
            task.touch()
            self._save_task_locked(task)
            return task

    # ---------------------------------------------------------- Trace 投影
    def update_trace(
        self,
        design_id: str,
        *,
        status: str,
        events_written: int,
        last_seq: int,
    ) -> DesignTask:
        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            task.trace = TraceInfo(
                status=status,
                events_written=events_written,
                last_seq=last_seq,
            )
            task.touch()
            self._save_task_locked(task)
            return task

    # ---------------------------------------------------------- 中断恢复
    def recover_interrupted(self, design_id: str | None = None) -> list[str]:
        targets = [design_id] if design_id else self.list_tasks()
        recovered: list[str] = []
        for candidate in targets:
            try:
                with self.task_lock(candidate):
                    task = self._load_locked(candidate)
                    active = [item for item in task.stages if item.status == "RUNNING"]
                    if not active:
                        continue
                    for stage in active:
                        record = stage.attempts[-1]
                        record.status = "EXECUTION_FAILED"
                        record.trace_status = "FAIL"
                        record.finished_at = utc_now()
                        record.error = {
                            "code": "PROCESS_INTERRUPTED",
                            "message": "任务在阶段执行期间中断，已标记为 EXECUTION_FAILED",
                            "detail_ref": None,
                        }
                        stage.status = "EXECUTION_FAILED"
                        task.errors.append(
                            ErrorRecord(
                                error_id=f"err-{len(task.errors) + 1:04d}",
                                stage=stage.stage_key,
                                attempt=record.attempt,
                                code="PROCESS_INTERRUPTED",
                                message="任务在阶段执行期间中断",
                            )
                        )
                    task.current_stage = None
                    task.overall_status = resolve_overall_status(task.stages)
                    task.trace = TraceInfo(
                        status="INCOMPLETE",
                        events_written=task.trace.events_written,
                        last_seq=task.trace.last_seq,
                    )
                    task.touch()
                    self._save_task_locked(task)
                    recovered.append(candidate)
            except DesignNotFound:
                continue
        return recovered

    # ------------------------------------------------- 能力缺失与下游跳过
    def mark_unsupported(
        self,
        design_id: str,
        stage_key: str,
        *,
        trace_file_status: str | None = None,
        trace_events_written: int | None = None,
        trace_last_seq: int | None = None,
    ) -> DesignTask:
        """required 阶段 applicable=false 时，任务判 UNSUPPORTED，下游 SKIPPED。"""
        if stage_key not in STAGE_ORDER:
            raise StageOrderViolation(f"unknown stage_key: {stage_key!r}")
        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            stage = task.stage(stage_key)
            if not stage.required:
                raise DesignError(f"stage {stage_key} is optional; it cannot force UNSUPPORTED")
            index = STAGE_ORDER.index(stage_key)
            already_applied = (
                not stage.applicable
                and stage.status == "SKIPPED"
                and all(item.status == "SKIPPED" for item in task.stages[index:])
            )
            if already_applied:
                return task
            reason = stage.applicability_reason or ApplicabilityReason(
                code="OUT_OF_VERIFIED_SCOPE",
                detail=f"{stage_key} is required but not applicable",
            )
            reason.validate()
            for item in task.stages[index:]:
                if item.stage_key == stage_key:
                    item.applicable = False
                    item.applicability_reason = reason
                    item.status = "SKIPPED"
                elif item.status in ("PENDING", "SKIPPED"):
                    item.status = "SKIPPED"
                    item.applicability_reason = reason
            if not any(
                error.stage == stage_key and error.code == reason.code for error in task.errors
            ):
                task.errors.append(
                    ErrorRecord(
                        error_id=f"err-{len(task.errors) + 1:04d}",
                        stage=stage_key,
                        attempt=max(stage.current_attempt, 1),
                        code=reason.code,
                        message=reason.detail,
                        detail_ref=reason.evidence_ref,
                    )
                )
            task.overall_status = "UNSUPPORTED"
            task.current_stage = None
            task.trace = TraceInfo(
                status=trace_file_status or task.trace.status,
                events_written=(
                    trace_events_written
                    if trace_events_written is not None
                    else task.trace.events_written
                ),
                last_seq=trace_last_seq if trace_last_seq is not None else task.trace.last_seq,
            )
            task.touch()
            self._save_task_locked(task)
            return task

    def skip_downstream(
        self,
        design_id: str,
        stage_key: str,
        *,
        reason_code: str,
        reason_detail: str,
        trace_file_status: str | None = None,
        trace_events_written: int | None = None,
        trace_last_seq: int | None = None,
    ) -> DesignTask:
        """阶段返回 UNSUPPORTED 后，把后续未启动阶段标记 SKIPPED。"""
        if stage_key not in STAGE_ORDER:
            raise StageOrderViolation(f"unknown stage_key: {stage_key!r}")
        with self.task_lock(design_id):
            task = self._load_locked(design_id)
            if reason_code in APPLICABILITY_CODES:
                reason = ApplicabilityReason(code=reason_code, detail=reason_detail)
            else:
                reason = ApplicabilityReason(
                    code="OUT_OF_VERIFIED_SCOPE",
                    detail=f"上游 {stage_key} 判定 UNSUPPORTED：{reason_detail}",
                )
            reason.validate()
            index = STAGE_ORDER.index(stage_key)
            for item in task.stages[index + 1 :]:
                if item.status == "PENDING":
                    item.status = "SKIPPED"
                    item.applicability_reason = reason
            task.overall_status = resolve_overall_status(task.stages)
            task.current_stage = None
            task.trace = TraceInfo(
                status=trace_file_status or task.trace.status,
                events_written=(
                    trace_events_written
                    if trace_events_written is not None
                    else task.trace.events_written
                ),
                last_seq=trace_last_seq if trace_last_seq is not None else task.trace.last_seq,
            )
            task.touch()
            self._save_task_locked(task)
            return task

    # ---------------------------------------------------------- 修改任务
    def create_modify_task(
        self,
        parent_design_id: str,
        requirement_text: str,
        *,
        weights: dict[str, float] | None = None,
        profile: str | None = None,
        source: str = "modification",
        idempotency_key: str | None = None,
    ) -> DesignTask:
        with self._root_lock():
            if idempotency_key:
                existing = self._lookup_idempotency_locked(idempotency_key)
                if existing:
                    return self._load_locked(existing)

            parent = self._load_locked(parent_design_id)
            if parent.overall_status != "PASS":
                raise DesignError(
                    f"parent task {parent_design_id} is {parent.overall_status}; modification requires PASS"
                )
            for stage_key in STAGE_ORDER[:-1]:
                if parent.stage(stage_key).status != "PASS":
                    raise DesignError(f"parent stage {stage_key} is not PASS")

            task = DesignTask.new(
                requirement_text,
                task_type="MODIFY_DESIGN",
                weights=weights if weights is not None else dict(parent.preferences.weights),
                profile=profile or parent.preferences.profile,
                source=source,
            )
            for stage_key in STAGE_ORDER[:-1]:
                inherited = task.stage(stage_key)
                inherited.required = True
                inherited.applicable = True
                inherited.status = "PASS"
                inherited.current_attempt = 1
                inherited.applicability_reason = None
                inherited.attempts = []

            directory = self.design_dir(task.design_id)
            directory.mkdir(parents=True, exist_ok=False)
            source_root = self.design_dir(parent_design_id)
            for artifact in parent.artifacts:
                data = (source_root / artifact.path).read_bytes()
                if sha256_bytes(data) != artifact.sha256:
                    raise DesignError(
                        f"parent artifact {artifact.artifact_id} hash mismatch; refusing to inherit"
                    )
                self._atomic_write_bytes(directory / artifact.path, data)
                task.artifacts.append(ArtifactRef.from_dict(artifact.to_dict()))

            task.overall_status = "CREATED"
            task.current_stage = None
            task.trace = TraceInfo()
            task.touch()
            self._save_task_locked(task)
            if idempotency_key:
                self._set_idempotency_locked(idempotency_key, task.design_id)
            return task


__all__ = [
    "ApplicabilityLocked",
    "ArtifactConflict",
    "DependencyNotMet",
    "DesignError",
    "DesignNotFound",
    "DesignStore",
    "StageAlreadyRunning",
    "StageNotApplicable",
    "StageOrderViolation",
    "StageTerminal",
    "default_design_root",
    "sha256_bytes",
    "sha256_file",
]
