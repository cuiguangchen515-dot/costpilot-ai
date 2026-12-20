"""project_manager：工程生命周期与图页解析。

合同（M3.0 实测，R1/R2）：
  - ``createProject`` 不会挂载到当前裸会话；必须关闭裸会话后 ``open --path``；
  - ``getReadyState()==ready`` 不代表工程树可读；必须轮询 ``getAllSchematicsInfo``；
  - 工程路径不靠猜：创建后必须能在磁盘上定位到 ``<name>/<name>.eprj3``，否则失败。
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .cli import (
    TEMPLATES,
    ExecutionModuleError,
    InvalidInputError,
    render_template,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3] / "local" / "eda"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
DEFAULT_DESCRIPTION = "CostPilot M3.4 module extraction regression"


@dataclass(frozen=True)
class ProjectRef:
    name: str
    eprj3: Path
    project_id: str
    session_id: str
    schematic_name: str | None = None
    schematic_uuid: str | None = None
    page_name: str | None = None
    page_uuid: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["eprj3"] = str(self.eprj3)
        return data


def _validate_name(name: str) -> None:
    if not name or not _NAME_RE.match(name):
        raise InvalidInputError(
            "project name must match ^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$", {"name": name}
        )


def _locate_project(parent: Path, name: str) -> Path:
    candidate = parent / name / f"{name}.eprj3"
    if candidate.exists():
        return candidate
    hits = sorted(parent.glob(f"*/{name}.eprj3"))
    if len(hits) == 1:
        return hits[0]
    raise ExecutionModuleError(
        "created project file was not found on disk; refusing to fabricate a path",
        {"expected": str(candidate), "matches": [str(p) for p in hits]},
    )


def create_project(
    cli: Any,
    name: str,
    *,
    parent: Path = PROJECT_ROOT,
    description: str = DEFAULT_DESCRIPTION,
    workdir: Path,
    log_prefix: str = "pm",
) -> ProjectRef:
    """创建全新工程并返回已挂载的会话引用。"""
    _validate_name(name)
    parent = Path(parent)
    if not parent.exists():
        raise ExecutionModuleError("EDA project parent directory does not exist", {"parent": str(parent)})

    bare_session = cli.open(None, log_name=f"{log_prefix}_open_bare")
    try:
        js = render_template(
            TEMPLATES / "create_project.js",
            Path(workdir) / f"{log_prefix}_create_project.js",
            {"__PROJECT_NAME__": name, "__DESCRIPTION__": description},
        )
        result = cli.invoke(bare_session, js, log_name=f"{log_prefix}_create_project")
    finally:
        cli.close(bare_session, log_name=f"{log_prefix}_close_bare")

    project_uuid = result.get("projectUuid") if isinstance(result, dict) else None
    if not project_uuid:
        raise ExecutionModuleError("createProject returned no projectUuid", {"result": result})

    eprj3 = _locate_project(parent, name)
    session_id = cli.open(eprj3, log_name=f"{log_prefix}_open_project")
    return ProjectRef(name=name, eprj3=eprj3, project_id=str(project_uuid), session_id=session_id)


def open_project(
    cli: Any,
    eprj3: Path | str,
    *,
    schematic_name: str | None = None,
    workdir: Path,
    log_prefix: str = "pm_open",
) -> ProjectRef:
    """打开已有工程并解析工程树；指定 schematic 不存在时不伪造结果。"""
    eprj3 = Path(eprj3)
    if not eprj3.exists():
        raise InvalidInputError("project file does not exist", {"eprj3": str(eprj3)})
    session_id = cli.open(eprj3, log_name=f"{log_prefix}_open")
    js = render_template(
        TEMPLATES / "resolve_project.js",
        Path(workdir) / f"{log_prefix}_resolve.js",
        {"__SCHEMATIC_NAME__": schematic_name or ""},
    )
    result = cli.invoke(session_id, js, log_name=f"{log_prefix}_resolve")
    if not isinstance(result, dict) or not result.get("ok") or not result.get("projectId"):
        raise ExecutionModuleError("failed to resolve project after open", {"result": result})
    if schematic_name and not result.get("found"):
        raise ExecutionModuleError(
            "requested schematic was not found after open",
            {"schematicName": schematic_name, "structure": result.get("structure")},
        )
    schematic = result.get("schematic") or {}
    page = result.get("page") or {}
    return ProjectRef(
        name=eprj3.stem,
        eprj3=eprj3,
        project_id=str(result["projectId"]),
        session_id=session_id,
        schematic_name=schematic.get("name"),
        schematic_uuid=schematic.get("uuid"),
        page_name=page.get("name"),
        page_uuid=page.get("uuid"),
    )


def ensure_schematic_page(
    cli: Any,
    project: ProjectRef,
    *,
    schematic_name: str = "Schematic2",
    workdir: Path,
    log_prefix: str = "pm_schematic",
) -> ProjectRef:
    """创建独立原理图页；实际名称以 EDA 返回为准。"""
    js = render_template(
        TEMPLATES / "create_schematic.js",
        Path(workdir) / f"{log_prefix}_create_schematic.js",
        {"__NEW_SCHEMATIC_NAME__": schematic_name},
    )
    result = cli.invoke(project.session_id, js, log_name=f"{log_prefix}_create_schematic")
    if not isinstance(result, dict) or not result.get("ok"):
        raise ExecutionModuleError("failed to create schematic page", {"result": result})
    schematic = result.get("schematic") or {}
    page = result.get("page") or {}
    return replace(
        project,
        project_id=str(result.get("projectId") or project.project_id),
        schematic_name=schematic.get("name"),
        schematic_uuid=schematic.get("uuid"),
        page_name=page.get("name"),
        page_uuid=page.get("uuid"),
    )


def save(cli: Any, project: ProjectRef, *, workdir: Path, log_prefix: str = "pm_save") -> dict[str, Any]:
    js = render_template(
        TEMPLATES / "save.js",
        Path(workdir) / f"{log_prefix}_save.js",
        {"__PROJECT_ID__": project.project_id},
    )
    result = cli.invoke(project.session_id, js, log_name=f"{log_prefix}_save")
    if not isinstance(result, dict) or not result.get("ok"):
        raise ExecutionModuleError("failed to save project", {"result": result})
    return result


def close(cli: Any, project: ProjectRef, *, log_prefix: str = "pm_close", destroy: bool = True) -> None:
    if not project.session_id:
        raise InvalidInputError("project has no active session", {"project": project.name})
    cli.close(project.session_id, log_name=f"{log_prefix}_close", destroy=destroy)


__all__ = [
    "DEFAULT_DESCRIPTION",
    "PROJECT_ROOT",
    "ProjectRef",
    "close",
    "create_project",
    "ensure_schematic_page",
    "open_project",
    "save",
]
