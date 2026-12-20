"""M3.4 的 CLI 日志包装：复用 scripts/m3_0/cli.py，日志写到 scripts/m3_4/logs/。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_base():
    spec = importlib.util.spec_from_file_location("m3_0_cli", HERE.parent / "m3_0" / "cli.py")
    if spec is None or spec.loader is None:
        raise SystemExit("cannot load scripts/m3_0/cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.LOGS = HERE / "logs"
    return module


if __name__ == "__main__":
    sys.exit(_load_base().main())
