"""加载本地器件参考数据（JSON）。

数据文件 ``data/components.json`` 只包含 datasheet 摘要级参数；
所有记录默认 ``REFERENCE_ONLY`` / ``UNVERIFIED``，除非显式核验了 LCSC 与库身份。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping

from .models import ComponentRecord

DATA_PATH = Path(__file__).resolve().parent / "data" / "components.json"


def load_records(path: Path | str | None = None) -> list[ComponentRecord]:
    target = Path(path) if path is not None else DATA_PATH
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("components.json must contain a list")
    return [ComponentRecord.model_validate(item) for item in payload]


def records_by_id(records: list[ComponentRecord]) -> Mapping[str, ComponentRecord]:
    return {record.record_id: record for record in records}


__all__ = ["DATA_PATH", "load_records", "records_by_id"]
