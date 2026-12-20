"""EDA CLI 调用与模块失败状态的唯一出口。

设计约束（来自 M3.0–M3.3 已验证事实）：
  - 只有 `lceda-pro` 返回 JSON 信封 ``{ok, value}`` 时才算成功；
  - 原始 argv / stdout / stderr / exitCode 必须可追溯，交给 scripts/m3_0/cli.py 留档；
  - 模块不得吞错，也不得把 API success 当作电气正确性证明。

本模块不导入任何 EDA 业务逻辑，只做进程调用、模板渲染与文件工具。
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

TEMPLATES = Path(__file__).resolve().parent / "templates"


class ExecutionModuleError(RuntimeError):
    """执行阶段失败，对应终态 ``EXECUTION_FAILED``。"""

    terminal_state = "EXECUTION_FAILED"

    def __init__(self, message: str, details: Any = None):
        super().__init__(message)
        self.details = details


class InvalidInputError(ExecutionModuleError):
    """调用者输入不完整或非法，不得进入 EDA 写操作，对应 ``NEEDS_INPUT``。"""

    terminal_state = "NEEDS_INPUT"


class UnsupportedError(ExecutionModuleError):
    """EDA 接口或能力不可用且无可行降级，对应 ``UNSUPPORTED``。"""

    terminal_state = "UNSUPPORTED"


class ValidationFailedError(ExecutionModuleError):
    """真实验证未通过，对应 ``VALIDATION_FAILED``。"""

    terminal_state = "VALIDATION_FAILED"


@dataclass
class CliRecord:
    argv: list[str]
    exit_code: int
    stdout: str
    stderr: str
    parsed: Any = None
    log_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "argv": self.argv,
            "exitCode": self.exit_code,
            "logName": self.log_name,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "parsed": self.parsed,
        }


@dataclass
class EdaCli:
    """对 ``scripts/m3_0/cli.py`` 的薄封装，可注入假实现用于单元测试。"""

    cli_path: Path
    cwd: Path
    timeout: float = 600.0
    records: list[CliRecord] = field(default_factory=list)

    def run(self, args: Iterable[str], log_name: str | None = None, timeout: float | None = None) -> CliRecord:
        cmd = [sys.executable, str(self.cli_path)]
        if log_name:
            cmd += ["--log", log_name]
        cmd += [str(a) for a in args]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(self.cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise ExecutionModuleError(
                f"EDA CLI timeout after {timeout or self.timeout}s: {' '.join(cmd)}"
            ) from exc
        parsed = None
        try:
            parsed = json.loads(proc.stdout)
        except Exception:
            parsed = None
        record = CliRecord(list(cmd), proc.returncode, proc.stdout, proc.stderr, parsed, log_name)
        self.records.append(record)
        return record

    def call(self, args: Iterable[str], log_name: str | None = None, timeout: float | None = None) -> Any:
        rec = self.run(args, log_name=log_name, timeout=timeout)
        if not isinstance(rec.parsed, dict) or rec.parsed.get("ok") is not True or "value" not in rec.parsed:
            raise ExecutionModuleError(
                "EDA CLI failed: "
                + " ".join(rec.argv)
                + f"\nexitCode={rec.exit_code}\nstdout={rec.stdout[:1200]}\nstderr={rec.stderr[:1200]}"
            )
        return rec.parsed["value"]

    def open(self, path: Path | str | None = None, log_name: str | None = None) -> str:
        args: list[str] = ["open"]
        if path is not None:
            args += ["--path", str(path).replace("\\", "/")]
        value = self.call(args, log_name=log_name)
        session_id = value.get("sessionId") if isinstance(value, dict) else None
        if not session_id:
            raise ExecutionModuleError(f"EDA open returned no sessionId: {value!r}")
        return str(session_id)

    def close(self, session_id: str, log_name: str | None = None, destroy: bool = True) -> None:
        args = ["session", "close", session_id]
        if destroy:
            args.append("--destroy")
        self.call(args, log_name=log_name)

    def invoke(
        self,
        session_id: str,
        code_file: Path,
        log_name: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        args = ["invoke", "--session", session_id, "--code-file", str(code_file).replace("\\", "/")]
        if timeout is not None:
            args += ["--timeout", str(int(timeout))]
        return self.call(args, log_name=log_name, timeout=(timeout / 1000.0 + 60.0) if timeout else None)


def render_template(template: Path, dest: Path, replacements: dict[str, str]) -> Path:
    text = template.read_text(encoding="utf-8")
    for key, value in replacements.items():
        text = text.replace(key, value)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    return dest


def json_literal(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


__all__ = [
    "CliRecord",
    "EdaCli",
    "ExecutionModuleError",
    "InvalidInputError",
    "UnsupportedError",
    "ValidationFailedError",
    "TEMPLATES",
    "json_literal",
    "read_json",
    "render_template",
    "sha256_file",
    "write_json",
]
