"""Domain service: project create / read / update / delete with validation."""
from __future__ import annotations

import logging
from typing import Optional

from ..core.exceptions import ConflictError, NotFoundError
from ..models import Project
from .storage import ProjectStorage

log = logging.getLogger(__name__)


class ProjectService:
    def __init__(self, storage: Optional[ProjectStorage] = None):
        self.storage = storage or ProjectStorage()

    def create(self, name: str, description: str = "", author: str = "") -> Project:
        if not name.strip():
            raise ConflictError("project name must not be empty")
        project = Project(name=name.strip(), description=description, author=author)
        self._persist(project)
        log.info("created project %s (%s)", project.id, project.name)
        return project

    def get(self, project_id: str) -> Project:
        data = self.storage.read_json(project_id)
        if data is None:
            raise NotFoundError(f"project '{project_id}' not found")
        return Project.model_validate(data)

    def list(self) -> list[dict]:
        return [dict(r) for r in self.storage.list_index()]

    def save(self, project: Project) -> Project:
        """Persist an in-memory project (full overwrite of its JSON file)."""
        project.touch()
        self._persist(project)
        log.info("saved project %s", project.id)
        return project

    def update(self, project_id: str, name: Optional[str] = None,
               description: Optional[str] = None) -> Project:
        project = self.get(project_id)
        if name is not None:
            if not name.strip():
                raise ConflictError("project name must not be empty")
            project.name = name.strip()
        if description is not None:
            project.description = description
        return self.save(project)

    def delete(self, project_id: str) -> None:
        if not self.storage.delete_file(project_id):
            raise NotFoundError(f"project '{project_id}' not found")
        self.storage.delete_index(project_id)
        log.info("deleted project %s", project_id)

    # ---- internals -----------------------------------------------------
    def _persist(self, project: Project) -> None:
        data = project.model_dump(mode="json")
        self.storage.write_json(project.id, data)
        self.storage.upsert_index(project.id, project.name, project.created_at, project.updated_at)
