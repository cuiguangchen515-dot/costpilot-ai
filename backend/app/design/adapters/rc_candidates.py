"""P0-MVP.3 RC 参数多候选枚举适配器。

在 M4.3.1 参数计算之外，用真实 EDA 器件库中的电阻/电容枚举可行组合：
- 每个 R×C 组合都独立计算截止频率、误差、负载偏移与阻抗约束；
- 只有同时满足 ±10% 截止频率、±10% 负载偏移、R 可行区间的组合才标记 viable；
- 不复制同一组参数，不虚构器件，不修改目标频率；
- 结果保留全部尝试，便于对 BLOCKED 给出真实证据。

本模块不依赖 EDA 进程，只消费真实器件快照（``RealDevice``）。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.schematic.models import RealDevice

_UNIT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([a-zA-ZµμΩ]*)\s*$")

_MULTIPLIERS = {
    "": 1.0,
    "r": 1.0,
    "ω": 1.0,
    "ohm": 1.0,
    "ohms": 1.0,
    "Ω": 1.0,
    "k": 1e3,
    "kω": 1e3,
    "kohm": 1e3,
    "m": 1e-3,
    "meg": 1e6,
    "g": 1e9,
    "f": 1.0,
    "h": 1.0,
    "u": 1e-6,
    "µ": 1e-6,
    "μ": 1e-6,
    "uf": 1e-6,
    "n": 1e-9,
    "nf": 1e-9,
    "p": 1e-12,
    "pf": 1e-12,
}


def parse_quantity(text: str, *, kind: str) -> float | None:
    """把器件标称值（``10k`` / ``8.2k`` / ``10nF`` / ``6.8uF``）解析为 SI 数值。"""
    if not isinstance(text, str):
        return None
    match = _UNIT_RE.match(text)
    if not match:
        return None
    number = float(match.group(1))
    suffix = match.group(2).lower()
    factor = _MULTIPLIERS.get(suffix)
    if factor is None:
        return None
    value = number * factor
    if kind == "resistor" and value <= 0:
        return None
    if kind == "capacitor" and value <= 0:
        return None
    return value


@dataclass(frozen=True)
class RCCandidate:
    candidate_id: str
    r_key: str
    r_nominal: str
    r_ohm: float
    c_key: str
    c_nominal: str
    c_farad: float
    cutoff_hz: float
    error_pct: float
    loading_shift_pct: float
    r_min_ohm: float
    r_max_ohm: float
    impedance_ok: bool
    device_bindable: bool
    viable: bool
    reject_reasons: list[str] = field(default_factory=list)
    rank: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "rank": self.rank,
            "r_key": self.r_key,
            "r_nominal": self.r_nominal,
            "r_ohm": self.r_ohm,
            "c_key": self.c_key,
            "c_nominal": self.c_nominal,
            "c_farad": self.c_farad,
            "cutoff_hz": self.cutoff_hz,
            "error_pct": self.error_pct,
            "loading_shift_pct": self.loading_shift_pct,
            "r_min_ohm": self.r_min_ohm,
            "r_max_ohm": self.r_max_ohm,
            "impedance_ok": self.impedance_ok,
            "device_bindable": self.device_bindable,
            "viable": self.viable,
            "reject_reasons": list(self.reject_reasons),
        }


def _bindable(device: RealDevice) -> bool:
    return sorted(p.number for p in device.pins) == sorted(p.number for p in device.pads)


def enumerate_rc_candidates(
    target_hz: float,
    source_impedance: float,
    load_impedance: float,
    devices: dict[str, RealDevice],
    *,
    max_error_pct: float = 10.0,
    max_loading_pct: float = 10.0,
) -> dict[str, Any]:
    """枚举真实器件组合；返回全部尝试与排名后的可行组合。"""
    if target_hz <= 0 or source_impedance <= 0 or load_impedance <= 0:
        raise ValueError("target_hz, source_impedance and load_impedance must be positive")

    resistors: list[tuple[str, RealDevice, float]] = []
    capacitors: list[tuple[str, RealDevice, float]] = []
    for key, device in sorted(devices.items()):
        if device.role == "resistor":
            value = parse_quantity(device.value, kind="resistor")
            if value is not None:
                resistors.append((key, device, value))
        elif device.role == "capacitor":
            value = parse_quantity(device.value, kind="capacitor")
            if value is not None:
                capacitors.append((key, device, value))

    r_min = 10.0 * source_impedance
    r_max = load_impedance / 10.0
    candidates: list[RCCandidate] = []
    for r_key, r_device, r_ohm in resistors:
        for c_key, c_device, c_farad in capacitors:
            cutoff = 1.0 / (2.0 * math.pi * r_ohm * c_farad)
            error = (cutoff - target_hz) / target_hz * 100.0
            loading = r_ohm / load_impedance * 100.0
            impedance_ok = r_min <= r_ohm <= r_max
            bindable = _bindable(r_device) and _bindable(c_device)
            reasons: list[str] = []
            if not impedance_ok:
                reasons.append(
                    f"R={r_ohm:g}Ω 不在可行区间 [{r_min:g},{r_max:g}]Ω"
                )
            if abs(error) > max_error_pct:
                reasons.append(
                    f"截止频率误差 {error:+.2f}% 超过 ±{max_error_pct:g}%"
                )
            if loading > max_loading_pct:
                reasons.append(
                    f"负载导致极点偏移 {loading:.2f}% 超过 {max_loading_pct:g}%"
                )
            if not bindable:
                reasons.append("器件符号引脚与封装焊盘映射不一致")
            cid = f"{r_key}+{c_key}"
            candidates.append(
                RCCandidate(
                    candidate_id=cid,
                    r_key=r_key,
                    r_nominal=r_device.value,
                    r_ohm=r_ohm,
                    c_key=c_key,
                    c_nominal=c_device.value,
                    c_farad=c_farad,
                    cutoff_hz=cutoff,
                    error_pct=error,
                    loading_shift_pct=loading,
                    r_min_ohm=r_min,
                    r_max_ohm=r_max,
                    impedance_ok=impedance_ok,
                    device_bindable=bindable,
                    viable=not reasons,
                    reject_reasons=reasons,
                )
            )

    candidates.sort(key=lambda item: (not item.viable, abs(item.error_pct), item.candidate_id))
    ranked: list[RCCandidate] = []
    rank = 0
    for item in candidates:
        if item.viable:
            rank += 1
            ranked.append(
                RCCandidate(
                    **{**item.__dict__, "rank": rank, "reject_reasons": list(item.reject_reasons)}
                )
            )
        else:
            ranked.append(item)

    viable = [item for item in ranked if item.viable]
    return {
        "schema": "P0_RC_Candidates.v1",
        "target_hz": target_hz,
        "source_impedance_ohm": source_impedance,
        "load_impedance_ohm": load_impedance,
        "constraints": {
            "max_error_pct": max_error_pct,
            "max_loading_pct": max_loading_pct,
            "r_min_ohm": r_min,
            "r_max_ohm": r_max,
        },
        "resistor_count": len(resistors),
        "capacitor_count": len(capacitors),
        "combination_count": len(ranked),
        "viable_count": len(viable),
        "best": viable[0].to_dict() if viable else None,
        "candidates": [item.to_dict() for item in ranked],
    }


def candidates_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return list(payload.get("candidates") or [])


def select_viable(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in candidates_from_payload(payload) if item.get("viable")]


def format_rejections(payload: dict[str, Any], limit: int = 6) -> str:
    rows: Iterable[dict[str, Any]] = candidates_from_payload(payload)
    best = sorted(rows, key=lambda item: abs(float(item.get("error_pct", 0.0))))[:limit]
    return "; ".join(
        f"{item['candidate_id']} fc={item['cutoff_hz']:.1f}Hz ({item['error_pct']:+.2f}%)"
        for item in best
    )


__all__ = [
    "RCCandidate",
    "candidates_from_payload",
    "enumerate_rc_candidates",
    "format_rejections",
    "parse_quantity",
    "select_viable",
]
