"""参数计算使用的确定性工程取值工具。

- E12 标称值选择（IEC 60063）用于电阻、电容、电感的工程取值；
- 所有函数均为纯函数，不依赖随机数或时间，保证同输入同输出；
- 取整仅用于消除浮点尾差，不改变物理量级。
"""
from __future__ import annotations

import math

E12_MANTISSAS: tuple[float, ...] = (
    1.0,
    1.2,
    1.5,
    1.8,
    2.2,
    2.7,
    3.3,
    3.9,
    4.7,
    5.6,
    6.8,
    8.2,
)

# E24 用于需要较高比例的反馈网络（运放增益、比较器分压）。
E24_MANTISSAS: tuple[float, ...] = (
    1.0,
    1.1,
    1.2,
    1.3,
    1.5,
    1.6,
    1.8,
    2.0,
    2.2,
    2.4,
    2.7,
    3.0,
    3.3,
    3.6,
    3.9,
    4.3,
    4.7,
    5.1,
    5.6,
    6.2,
    6.8,
    7.5,
    8.2,
    9.1,
)


def _decade(value: float) -> float:
    return 10.0 ** math.floor(math.log10(value))


def e12_nearest(value: float) -> float:
    """返回最接近的 E12 标称值（跨数量级）。"""
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"E12 selection requires a positive finite value, got {value!r}")
    decade = _decade(value)
    normalized = value / decade
    candidates = E12_MANTISSAS + (10.0,)
    best = min(candidates, key=lambda m: abs(math.log(m / normalized)))
    return _clean(best * decade)


def e12_ceil(value: float) -> float:
    """返回不小于给定值的最小 E12 标称值（跨数量级）。"""
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"E12 selection requires a positive finite value, got {value!r}")
    decade = _decade(value)
    normalized = value / decade
    for mantissa in E12_MANTISSAS:
        if mantissa >= normalized * (1.0 - 1e-12):
            return _clean(mantissa * decade)
    return _clean(10.0 * decade)


def e12_floor(value: float) -> float:
    """返回不大于给定值的最大 E12 标称值（跨数量级）。"""
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"E12 selection requires a positive finite value, got {value!r}")
    decade = _decade(value)
    normalized = value / decade
    chosen = None
    for mantissa in E12_MANTISSAS:
        if mantissa <= normalized * (1.0 + 1e-12):
            chosen = mantissa
    if chosen is None:
        return _clean(E12_MANTISSAS[-1] * decade / 10.0)
    return _clean(chosen * decade)


def e24_nearest(value: float) -> float:
    """返回最接近的 E24 标称值（跨数量级）。"""
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"E24 selection requires a positive finite value, got {value!r}")
    decade = _decade(value)
    normalized = value / decade
    candidates = E24_MANTISSAS + (10.0,)
    best = min(candidates, key=lambda m: abs(math.log(m / normalized)))
    return _clean(best * decade)


def e24_ceil(value: float) -> float:
    """返回不小于给定值的最小 E24 标称值（跨数量级）。"""
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"E24 selection requires a positive finite value, got {value!r}")
    decade = _decade(value)
    normalized = value / decade
    for mantissa in E24_MANTISSAS:
        if mantissa >= normalized * (1.0 - 1e-12):
            return _clean(mantissa * decade)
    return _clean(10.0 * decade)


def e24_floor(value: float) -> float:
    """返回不大于给定值的最大 E24 标称值（跨数量级）。"""
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"E24 selection requires a positive finite value, got {value!r}")
    decade = _decade(value)
    normalized = value / decade
    chosen = None
    for mantissa in E24_MANTISSAS:
        if mantissa <= normalized * (1.0 + 1e-12):
            chosen = mantissa
    if chosen is None:
        return _clean(E24_MANTISSAS[-1] * decade / 10.0)
    return _clean(chosen * decade)


def _clean(value: float) -> float:
    """消除 1.2000000000000002 之类的浮点尾差。"""
    if value == 0:
        return 0.0
    magnitude = math.floor(math.log10(abs(value)))
    digits = 9 - magnitude
    return float(f"{value:.{max(digits, 0)}f}")


def series_resistance(value: float) -> float:
    return e12_nearest(value)


def series_capacitance(value: float) -> float:
    return e12_nearest(value)


def series_inductance(value: float) -> float:
    return e12_nearest(value)


__all__ = [
    "E12_MANTISSAS",
    "E24_MANTISSAS",
    "e12_ceil",
    "e12_floor",
    "e12_nearest",
    "e24_ceil",
    "e24_floor",
    "e24_nearest",
    "series_capacitance",
    "series_inductance",
    "series_resistance",
]
