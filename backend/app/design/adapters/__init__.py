"""P0 阶段适配器。"""
from __future__ import annotations

from .base import (
    CallableAdapter,
    StageAdapter,
    StageContext,
    StageOutcome,
    normalize_outcome,
)

__all__ = [
    "CallableAdapter",
    "StageAdapter",
    "StageContext",
    "StageOutcome",
    "normalize_outcome",
]
