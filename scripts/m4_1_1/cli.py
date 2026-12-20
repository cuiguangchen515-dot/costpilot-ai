"""M4.1.1 的 CLI 日志包装：复用 scripts/m3_0/cli.py 的调用与留档逻辑。

与 ``scripts/m3_4/cli.py`` 的区别：
  - 日志目录可通过 ``M4_1_1_LOG_DIR`` 指向独立运行目录，避免覆盖 M3.4 冻结日志；
  - 对 ``invoke`` 子命令保护 EDA 侧 ``--timeout`` 预算：M3.0 包装器自身也有
    ``--timeout``（进程超时秒），argparse 会把它消费掉。这里先把 invoke 的
    ``--timeout`` 暂存为 ``--eda-invoke-timeout``，解析后再原样传递给 lceda-pro，
    因此日志中的真实 argv 仍包含 ``--timeout <ms>``。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_base():
    spec = importlib.util.spec_from_file_location("m3_0_cli", HERE.parent / "m3_0" / "cli.py")
    if spec is None or spec.loader is None:
        raise SystemExit("cannot load scripts/m3_0/cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    override = os.environ.get("M4_1_1_LOG_DIR")
    module.LOGS = Path(override) if override else (HERE / "logs")
    return module


def _protect_invoke_timeout(argv: list[str]) -> list[str]:
    if "invoke" not in argv:
        return argv
    protected: list[str] = []
    index = 0
    while index < len(argv):
        if argv[index] == "--timeout" and index + 1 < len(argv):
            protected.extend(["--eda-invoke-timeout", argv[index + 1]])
            index += 2
            continue
        protected.append(argv[index])
        index += 1
    return protected


def main() -> int:
    base = _load_base()
    argv = _protect_invoke_timeout(list(sys.argv[1:]))
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--log", default=None)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--eda-invoke-timeout", default=None)
    args, rest = ap.parse_known_args(argv)
    if not rest:
        print(base.__doc__)
        return 2

    proc_timeout = float(args.timeout)
    if args.eda_invoke_timeout is not None:
        try:
            budget_ms = int(args.eda_invoke_timeout)
        except ValueError:
            print(json.dumps({"ok": False, "error": {"code": "INVALID_TIMEOUT"}}, ensure_ascii=False))
            return 2
        # 把 invoke 的真实预算放回 lceda-pro 参数中（保持与 Trace 记录相同的顺序）
        rest = rest + ["--timeout", str(budget_ms)]
        proc_timeout = max(proc_timeout, budget_ms / 1000.0 + 30.0)

    started = datetime.now(timezone.utc).isoformat()
    code, out, err = base.run(rest, timeout=proc_timeout)
    record = {"ts": started, "argv": rest, "exitCode": code, "stdout": out, "stderr": err}
    parsed = None
    try:
        parsed = json.loads(out)
    except Exception:  # noqa: BLE001
        pass
    if args.log:
        base.LOGS.mkdir(parents=True, exist_ok=True)
        (base.LOGS / f"{args.log}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if parsed is not None:
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
    else:
        print(out)
        if err:
            print(err, file=sys.stderr)
    return 0 if code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
