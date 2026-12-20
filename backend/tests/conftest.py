"""Shared pytest fixtures.

Each test session gets a throwaway data directory (tmp_path) so no test ever
touches the real data/ folder, and the API service is pointed at it.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import projects as projects_api
from app.main import create_app
from app.services.project_service import ProjectService
from app.services.storage import ProjectStorage


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    d = tmp_path / "data"
    d.mkdir()
    return d


@pytest.fixture
def service(data_dir: Path) -> ProjectService:
    return ProjectService(storage=ProjectStorage(data_dir))


@pytest.fixture
def client(service: ProjectService, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    # Point the API module's global service at the temp-backed one.
    monkeypatch.setattr(projects_api, "_service", service)
    return TestClient(create_app())
