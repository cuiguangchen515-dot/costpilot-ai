"""Trace 路径隐私与规范化（M4.0-R2 第 5 节）。

规则：
- 默认使用相对 run 根目录的路径；
- 不保存用户名、个人目录或绝对路径；
- 规范化后禁止 ``..`` 越界；
- SHA256 仍针对真实文件内容计算。
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

PATH_BASIS = "run_root_relative"


class PathPrivacyError(ValueError):
    """路径不在 run 根目录内，或规范化后仍越界。"""


def normalize_run_relative(run_root: Path | str, path: Path | str) -> str:
    """把路径规范化为 run 根目录下的 POSIX 相对路径。"""
    root = Path(run_root).resolve()
    target = Path(path)
    if not target.is_absolute():
        target = root / target
    resolved = target.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise PathPrivacyError(
            f"path is outside run root: {target} (run_root={root})"
        ) from exc
    parts = relative.parts
    if any(part == ".." for part in parts):
        raise PathPrivacyError(f"path escapes run root after normalization: {relative}")
    return relative.as_posix()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_ref(run_root: Path | str, path: Path | str) -> dict[str, Any]:
    """生成可迁移的文件引用：相对路径 + 字节数 + 内容 SHA256。"""
    target = Path(path)
    if not target.is_absolute():
        target = Path(run_root) / target
    return {
        "path": normalize_run_relative(run_root, target),
        "path_basis": PATH_BASIS,
        "sha256": sha256_file(target),
        "bytes": target.stat().st_size,
    }


__all__ = [
    "PATH_BASIS",
    "PathPrivacyError",
    "file_ref",
    "normalize_run_relative",
    "sha256_bytes",
    "sha256_file",
]
