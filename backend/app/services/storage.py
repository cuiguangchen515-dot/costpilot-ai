"""Low-level persistence: one JSON file per project + a SQLite metadata index.

The full project graph is stored as JSON (the canonical engineering format). A
small SQLite index keeps (id, name, timestamps) so listing projects does not
require deserialising every file.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from ..core.config import get_settings


class ProjectStorage:
    def __init__(self, data_dir: Optional[Path] = None):
        settings = get_settings()
        self.data_dir = Path(data_dir) if data_dir else Path(settings.data_dir)
        self.projects_dir = self.data_dir / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "index.db"
        self._init_index()

    # ---- index ---------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_index(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    # ---- json file -----------------------------------------------------
    def _file(self, project_id: str) -> Path:
        return self.projects_dir / f"{project_id}.json"

    def write_json(self, project_id: str, data: dict[str, Any]) -> None:
        path = self._file(project_id)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)  # atomic-ish on Windows when target doesn't exist

    def read_json(self, project_id: str) -> Optional[dict[str, Any]]:
        path = self._file(project_id)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def delete_file(self, project_id: str) -> bool:
        path = self._file(project_id)
        if path.exists():
            path.unlink()
            return True
        return False

    # ---- index ops -----------------------------------------------------
    def upsert_index(
        self, project_id: str, name: str, created_at: datetime, updated_at: datetime
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (id, name, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    updated_at = excluded.updated_at
                """,
                (project_id, name, created_at.isoformat(), updated_at.isoformat()),
            )
            conn.commit()

    def delete_index(self, project_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()

    def list_index(self) -> list[sqlite3.Row]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, created_at, updated_at FROM projects ORDER BY updated_at DESC"
            ).fetchall()
        return rows
