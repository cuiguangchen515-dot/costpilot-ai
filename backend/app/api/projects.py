"""Project CRUD API."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from ..models import Project
from ..services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])

# A single service instance for the app. Tests may override via dependency.
_service = ProjectService()


def get_service() -> ProjectService:
    return _service


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    author: str = ""


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = None


@router.get("", response_model=list[dict])
def list_projects() -> list[dict]:
    return get_service().list()


@router.post("", response_model=Project, status_code=201)
def create_project(payload: ProjectCreate) -> Project:
    return get_service().create(payload.name, payload.description, payload.author)


@router.get("/{project_id}", response_model=Project)
def get_project(project_id: str) -> Project:
    return get_service().get(project_id)


@router.put("/{project_id}", response_model=Project)
def update_project(project_id: str, payload: ProjectUpdate) -> Project:
    return get_service().update(project_id, payload.name, payload.description)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str) -> Response:
    get_service().delete(project_id)
    return Response(status_code=204)
