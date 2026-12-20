"""Base types shared by all data models."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# A unique identifier is a uuid4 hex string. Stored as str (not uuid.UUID) so the
# JSON representation is stable and identical on disk, in SQLite and over HTTP.
ID = Annotated[str, Field(min_length=8, max_length=64)]


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampedModel(BaseModel):
    """Base for entities that carry creation/update timestamps."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    def touch(self) -> None:
        self.updated_at = utcnow()
