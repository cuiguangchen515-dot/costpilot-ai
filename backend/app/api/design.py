"""P0-MVP.4 `/api/design` 产品 API。

只做任务生命周期与文件读取，所有设计逻辑由统一编排器与 M4 适配器完成。
真实 EDA/SPICE 执行在后台线程中进行，HTTP 请求只轮询状态。
"""
from __future__ import annotations

import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..core.exceptions import ConflictError, NotFoundError
from ..design.adapters.m4 import M4Config, register_m4_adapters
from ..design.models import DesignTask, STAGE_ORDER
from ..design.orchestrator import DesignOrchestrator
from ..design.store import DesignError, DesignNotFound, DesignStore

log = logging.getLogger(__name__)
router = APIRouter(prefix="/design", tags=["design"])

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT = Path(os.environ.get("COSTPILOT_DESIGN_DIR", REPO_ROOT / "data" / "p0_designs"))

_store = DesignStore(DEFAULT_ROOT, fsync=False)
_orchestrator = DesignOrchestrator(_store)
register_m4_adapters(_orchestrator, M4Config.from_env())

_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="p0-design")
_running: set[str] = set()
_pending: dict[str, Callable[[], DesignTask]] = {}
_running_lock = threading.Lock()


def get_store() -> DesignStore:
    return _store


def get_orchestrator() -> DesignOrchestrator:
    return _orchestrator


# ------------------------------------------------------------------ 请求模型
class DesignCreate(BaseModel):
    requirement: str = Field(min_length=1, max_length=2000)
    source_impedance: float | None = Field(default=None, gt=0)
    load: float | None = Field(default=None, gt=0)
    weights: dict[str, float] | None = None
    profile: str = "balanced"
    auto_run: bool = True


class DesignInputs(BaseModel):
    source_impedance: float | None = Field(default=None, gt=0)
    load: float | None = Field(default=None, gt=0)
    cutoff_frequency: float | None = Field(default=None, gt=0)
    auto_run: bool = True


class DesignRetry(BaseModel):
    source_impedance: float | None = Field(default=None, gt=0)
    load: float | None = Field(default=None, gt=0)
    cutoff_frequency: float | None = Field(default=None, gt=0)
    auto_run: bool = True


class DesignModify(BaseModel):
    requirement: str = Field(min_length=1, max_length=2000)
    change: dict[str, Any] | None = None
    auto_run: bool = True


# ------------------------------------------------------------------ 后台执行
def _supplied(payload: BaseModel) -> dict[str, Any]:
    data = payload.model_dump(exclude={"auto_run"})
    return {key: value for key, value in data.items() if value is not None}


def _start(design_id: str, worker: Callable[[], DesignTask]) -> bool:
    """启动后台执行；若同一任务已在运行，则排队一次后续动作。

    前端可能在任务刚创建（首轮解析返回 NEEDS_INPUT）时立即补充输入，
    此时必须把补充输入排队到当前 job 之后，而不是丢弃或并发写 task.json。
    """
    with _running_lock:
        if design_id in _running:
            _pending[design_id] = worker
            return True
        _running.add(design_id)

    def job() -> None:
        try:
            worker()
        except Exception:  # noqa: BLE001 - 后台异常必须保留在日志，不伪造状态
            log.exception("design job failed: %s", design_id)
        finally:
            with _running_lock:
                nxt = _pending.pop(design_id, None)
                if nxt is None:
                    _running.discard(design_id)
            if nxt is not None:
                _submit_job(design_id, nxt)

    _executor.submit(job)
    return True


def _submit_job(design_id: str, worker: Callable[[], DesignTask]) -> None:
    def job() -> None:
        try:
            worker()
        except Exception:  # noqa: BLE001
            log.exception("design job failed: %s", design_id)
        finally:
            with _running_lock:
                nxt = _pending.pop(design_id, None)
                if nxt is None:
                    _running.discard(design_id)
            if nxt is not None:
                _submit_job(design_id, nxt)

    _executor.submit(job)


def _is_running(design_id: str) -> bool:
    with _running_lock:
        return design_id in _running


def _load(store: DesignStore, design_id: str) -> DesignTask:
    try:
        return store.load_task(design_id)
    except DesignNotFound as exc:
        raise NotFoundError(f"design task not found: {design_id}") from exc
    except DesignError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _task_payload(task: DesignTask, store: DesignStore) -> dict[str, Any]:
    return {
        **task.to_dict(),
        "running": _is_running(task.design_id),
        "design_dir": str(store.design_dir(task.design_id)),
    }


def _stage_payload(stage: Any) -> dict[str, Any]:
    return {
        **stage.to_dict(),
        "attempts": [attempt.to_dict() for attempt in stage.attempts],
    }


# ------------------------------------------------------------------ 任务
@router.post("/tasks", status_code=201)
def create_design(
    payload: DesignCreate,
    store: DesignStore = Depends(get_store),
    orchestrator: DesignOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    try:
        task = store.create_task(
            payload.requirement, weights=payload.weights, profile=payload.profile
        )
    except Exception as exc:  # noqa: BLE001 - 任务参数错误按 422 返回
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    supplied = _supplied(payload)
    if payload.auto_run:
        _start(
            task.design_id,
            lambda: orchestrator.resume(task.design_id, supplied_input=supplied),
        )
    return _task_payload(task, store)


@router.get("/tasks")
def list_designs(store: DesignStore = Depends(get_store)) -> list[dict[str, Any]]:
    summaries = []
    for design_id in store.list_tasks():
        try:
            task = store.load_task(design_id)
        except DesignError:
            continue
        summaries.append(
            {
                "design_id": task.design_id,
                "requirement": task.requirement.text,
                "overall_status": task.overall_status,
                "current_stage": task.current_stage,
                "updated_at": task.updated_at,
                "task_type": task.task_type,
                "running": _is_running(task.design_id),
            }
        )
    summaries.sort(key=lambda item: item["updated_at"], reverse=True)
    return summaries


@router.get("/tasks/{design_id}")
def get_design(
    design_id: str, store: DesignStore = Depends(get_store)
) -> dict[str, Any]:
    return _task_payload(_load(store, design_id), store)


@router.get("/tasks/{design_id}/stages")
def get_stages(
    design_id: str, store: DesignStore = Depends(get_store)
) -> list[dict[str, Any]]:
    task = _load(store, design_id)
    return [_stage_payload(stage) for stage in task.stages]


@router.get("/tasks/{design_id}/stages/{stage_key}")
def get_stage(
    design_id: str, stage_key: str, store: DesignStore = Depends(get_store)
) -> dict[str, Any]:
    task = _load(store, design_id)
    try:
        return _stage_payload(task.stage(stage_key))
    except KeyError as exc:
        raise NotFoundError(f"unknown stage: {stage_key}") from exc


# ------------------------------------------------------------------ 输入/重试
@router.post("/tasks/{design_id}/inputs")
def supply_inputs(
    design_id: str,
    payload: DesignInputs,
    store: DesignStore = Depends(get_store),
    orchestrator: DesignOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    task = _load(store, design_id)
    if payload.auto_run:
        _start(
            design_id,
            lambda: orchestrator.resume(design_id, supplied_input=_supplied(payload)),
        )
    return _task_payload(task, store)


@router.post("/tasks/{design_id}/retry")
def retry_design(
    design_id: str,
    payload: DesignRetry,
    store: DesignStore = Depends(get_store),
    orchestrator: DesignOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    task = _load(store, design_id)
    if payload.auto_run:
        _start(
            design_id,
            lambda: orchestrator.resume(design_id, supplied_input=_supplied(payload)),
        )
    return _task_payload(task, store)


@router.post("/tasks/{design_id}/modify", status_code=201)
def modify_design(
    design_id: str,
    payload: DesignModify,
    store: DesignStore = Depends(get_store),
    orchestrator: DesignOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    try:
        task = store.create_modify_task(design_id, payload.requirement)
    except DesignNotFound as exc:
        raise NotFoundError(f"parent design not found: {design_id}") from exc
    except DesignError as exc:
        raise ConflictError(str(exc)) from exc
    supplied = {"change": payload.change} if payload.change else {}
    if payload.auto_run:
        _start(
            task.design_id,
            lambda: orchestrator.resume(task.design_id, supplied_input=supplied),
        )
    return _task_payload(task, store)


# ------------------------------------------------------------------ 产物/证据
@router.get("/tasks/{design_id}/artifacts")
def list_artifacts(
    design_id: str, store: DesignStore = Depends(get_store)
) -> list[dict[str, Any]]:
    task = _load(store, design_id)
    return [artifact.to_dict() for artifact in task.artifacts]


@router.get("/tasks/{design_id}/artifacts/{kind}")
def get_artifact(
    design_id: str, kind: str, store: DesignStore = Depends(get_store)
) -> Any:
    task = _load(store, design_id)
    refs = [item for item in task.artifacts if item.kind == kind]
    if not refs:
        raise NotFoundError(f"artifact kind not found: {kind}")
    ref = max(refs, key=lambda item: (STAGE_ORDER.index(item.produced_by_stage), item.attempt))
    path = store.design_dir(design_id) / ref.path
    if not path.exists():
        raise NotFoundError(f"artifact file missing: {ref.path}")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/tasks/{design_id}/trace")
def get_trace(
    design_id: str, store: DesignStore = Depends(get_store)
) -> list[dict[str, Any]]:
    _load(store, design_id)
    path = store.trace_path(design_id)
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if text:
            events.append(json.loads(text))
    return events


@router.get("/tasks/{design_id}/files/{file_path:path}")
def get_file(
    design_id: str, file_path: str, store: DesignStore = Depends(get_store)
) -> Any:
    _load(store, design_id)
    root = store.design_dir(design_id).resolve()
    target = (root / file_path).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise NotFoundError("file path escapes design directory") from exc
    if not target.exists() or not target.is_file():
        raise NotFoundError(f"file not found: {file_path}")
    if target.suffix.lower() == ".json":
        return json.loads(target.read_text(encoding="utf-8"))
    return {"path": file_path, "content": target.read_text(encoding="utf-8")}


__all__ = ["router", "get_store", "get_orchestrator"]
