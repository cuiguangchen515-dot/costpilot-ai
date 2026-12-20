"""P0 真实器件覆盖层。

M4.4.1 的 ``DEVICES`` 是冻结基线，只包含三个历史案例用到的器件。
P0 的 2kHz RC 需要额外真实器件（8.2k 1% 等）。本模块提供：

- 从 ``data/p0_device_probe.json`` 加载只读探测得到的真实器件；
- 与 M4 ``DEVICES`` 合并为适配层内部注册表；
- 在执行 M4.4.1 绑定期间把新增器件临时注入 ``DEVICES``（不改源码、
  不覆盖已有 key），执行结束后恢复，避免污染冻结基线。

所有器件必须通过 ``RealDevice`` 校验（真实 UUID、引脚/焊盘一致、有证据）。
"""
from __future__ import annotations

import contextlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from app.schematic.devices import DEVICES as M4_DEVICES
from app.schematic.models import RealDevice

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OVERLAY = REPO_ROOT / "data" / "p0_device_probe.json"


@dataclass(frozen=True)
class DeviceOverlay:
    path: Path
    meta: dict[str, Any]
    devices: dict[str, RealDevice]


def load_overlay(path: Path | str | None = None) -> DeviceOverlay:
    target = Path(path) if path is not None else DEFAULT_OVERLAY
    if not target.exists():
        return DeviceOverlay(path=target, meta={"status": "MISSING"}, devices={})
    payload = json.loads(target.read_text(encoding="utf-8"))
    devices: dict[str, RealDevice] = {}
    for item in payload.get("devices") or []:
        device = RealDevice.model_validate(item)
        if device.key in devices:
            raise ValueError(f"duplicate overlay device key: {device.key}")
        if device.key in M4_DEVICES:
            raise ValueError(
                f"overlay device {device.key} collides with frozen M4 device; "
                "use a new key instead of overriding the baseline"
            )
        devices[device.key] = device
    return DeviceOverlay(
        path=target,
        meta={k: v for k, v in payload.items() if k != "devices"},
        devices=devices,
    )


def merged_registry(path: Path | str | None = None) -> dict[str, RealDevice]:
    registry = dict(M4_DEVICES)
    registry.update(load_overlay(path).devices)
    return registry


@contextlib.contextmanager
def bind_registry(registry: dict[str, RealDevice]) -> Iterator[None]:
    """临时把覆盖层器件注入 M4 ``DEVICES``，供冻结 binder 使用。"""
    added: list[str] = []
    for key, device in registry.items():
        if key in M4_DEVICES:
            continue
        M4_DEVICES[key] = device
        added.append(key)
    try:
        yield
    finally:
        for key in added:
            M4_DEVICES.pop(key, None)


def find_device(registry: dict[str, RealDevice], key: str) -> RealDevice:
    try:
        return registry[key]
    except KeyError as exc:
        raise KeyError(f"real device not found in registry: {key}") from exc


__all__ = [
    "DEFAULT_OVERLAY",
    "DeviceOverlay",
    "bind_registry",
    "find_device",
    "load_overlay",
    "merged_registry",
]
