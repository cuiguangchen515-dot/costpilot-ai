"""M2 嘉立创EDA专业版 CLI 调用助手（lceda-pro 4.1.x）。

用法：
  python cli.py doctor
  python cli.py --log 21_cli_help -- --help
  python cli.py open --path "local/eda/example.eprj3"
  python cli.py invoke --session <id> --code-file probes/xx.js --timeout 120000
  python cli.py session list
  python cli.py doc api --class-name DMT_Project

约定：
  - lceda-pro 的输出是 JSON（{ok,value,logs,durationMs} 或 {ok:false,error}）。
  - `--log NAME` 会把原始 stdout/stderr/exitCode 一并写入 logs/NAME.json，
    便于作为 M2 的真实执行日志留档。
  - 参数原样透传给 lceda-pro，不做任何改写；请用正斜杠路径。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGS = HERE / "logs"
DEFAULT_EXE = HERE.parents[1] / "local" / "bin" / "lceda-pro.exe"


def resolve_exe() -> str:
    import os

    exe = os.environ.get("LCEDA_CLI") or str(DEFAULT_EXE)
    if not Path(exe).exists():
        raise SystemExit(f"lceda-pro not found: {exe} (set LCEDA_CLI)")
    return exe


def run(args: list[str], timeout: float | None = None) -> tuple[int, str, str]:
    exe = resolve_exe()
    proc = subprocess.run(
        [exe, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc.returncode, proc.stdout, proc.stderr


def main() -> int:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--log", default=None, help="logs/<name>.json 留档名")
    ap.add_argument("--timeout", type=float, default=180.0, help="进程超时秒")
    args, rest = ap.parse_known_args()

    if not rest:
        print(__doc__)
        return 2

    started = datetime.now(timezone.utc).isoformat()
    code, out, err = run(rest, timeout=args.timeout)

    record = {
        "ts": started,
        "argv": rest,
        "exitCode": code,
        "stdout": out,
        "stderr": err,
    }
    parsed = None
    try:
        parsed = json.loads(out)
    except Exception:
        pass

    if args.log:
        LOGS.mkdir(parents=True, exist_ok=True)
        (LOGS / f"{args.log}.json").write_text(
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
