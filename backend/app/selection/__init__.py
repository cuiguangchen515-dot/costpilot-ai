"""M4.3.2 器件选型引擎。

统一 Component Constraint 模型 + 真实器件参考数据 + 五态匹配。
不执行 EDA，不生成 UUID，不做 SPICE。
"""
from __future__ import annotations

from .engine import LIMITATIONS, evaluate, select
from .loader import DATA_PATH, load_records, records_by_id
from .models import (
    SELECTION_ENGINE_VERSION,
    CandidateSelection,
    ComponentKind,
    ComponentRecord,
    ComponentRequirement,
    Limit,
    MatchStatus,
    ParamDatum,
    PinRequirement,
    RejectedRecord,
    ReportStatus,
    SelectionBundle,
    SelectionCheck,
    SelectionReport,
    TemperatureRange,
    TrustState,
    canonical_json,
)

__all__ = [
    "CandidateSelection",
    "ComponentKind",
    "ComponentRecord",
    "ComponentRequirement",
    "DATA_PATH",
    "LIMITATIONS",
    "Limit",
    "MatchStatus",
    "ParamDatum",
    "PinRequirement",
    "RejectedRecord",
    "ReportStatus",
    "SELECTION_ENGINE_VERSION",
    "SelectionBundle",
    "SelectionCheck",
    "SelectionReport",
    "TemperatureRange",
    "TrustState",
    "canonical_json",
    "evaluate",
    "load_records",
    "records_by_id",
    "select",
]
