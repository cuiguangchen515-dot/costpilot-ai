"""仿真结果分析：解析 ngspice wrdata CSV，计算可解释的测量值。"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Callable

from .models import Measurement, SimulationCase

_OP_RE = re.compile(r"v\(out\)\s*=\s*([-+0-9.eE]+)")


def read_wrdata(path: Path) -> list[list[float]]:
    rows: list[list[float]] = []
    if not path.exists():
        return rows
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("*"):
            continue
        parts = line.replace(",", " ").split()
        try:
            values = [float(part) for part in parts]
        except ValueError:
            continue
        if values:
            rows.append(values)
    return rows


def _crossings(
    times: list[float], values: list[float], level: float, direction: str
) -> list[float]:
    result: list[float] = []
    for index in range(1, len(values)):
        a, b = values[index - 1], values[index]
        if direction == "up" and a < level <= b:
            span = b - a
            frac = 0.0 if span == 0 else (level - a) / span
            result.append(times[index - 1] + frac * (times[index] - times[index - 1]))
        elif direction == "down" and a > level >= b:
            span = b - a
            frac = 0.0 if span == 0 else (level - a) / span
            result.append(times[index - 1] + frac * (times[index] - times[index - 1]))
    return result


def _measurement(
    name: str,
    value: float | None,
    unit: str,
    low: float | None,
    high: float | None,
    *,
    note: str = "",
) -> Measurement:
    if value is None or not math.isfinite(value):
        return Measurement(
            name=name, value=None, unit=unit, status="UNKNOWN", expected_min=low,
            expected_max=high, note=note or "未获得有效测量值",
        )
    passed = (low is None or value >= low) and (high is None or value <= high)
    return Measurement(
        name=name,
        value=float(value),
        unit=unit,
        status="PASS" if passed else "FAIL",
        expected_min=low,
        expected_max=high,
        note=note,
    )


def _analyze_555(case: SimulationCase, workdir: Path) -> list[Measurement]:
    rows = read_wrdata(workdir / "555.csv")
    if not rows:
        return [_measurement("frequency", None, "Hz", 0.9, 1.1, note="555.csv 缺失或为空")]
    times = [row[0] for row in rows]
    out = [row[1] for row in rows]
    tim = [row[2] for row in rows]
    current = [abs(row[3]) if len(row) > 3 else 0.0 for row in rows]
    stop = max(times)
    settle = stop * 0.25
    rising = [t for t in _crossings(times, out, 2.5, "up") if t >= settle]
    falling = [t for t in _crossings(times, out, 2.5, "down") if t >= settle]
    if len(rising) < 3 or len(falling) < 2:
        return [_measurement("frequency", None, "Hz", 0.9, 1.1,
                             note=f"上升沿不足：rising={len(rising)} falling={len(falling)}")]
    periods = [rising[i] - rising[i - 1] for i in range(1, len(rising))]
    frequency = 1.0 / (sum(periods) / len(periods))
    high_times = []
    for i in range(len(rising) - 1):
        fall = next((f for f in falling if rising[i] < f < rising[i + 1]), None)
        if fall is not None:
            high_times.append((fall - rising[i]) / (rising[i + 1] - rising[i]))
    duty = sum(high_times) / len(high_times) * 100.0 if high_times else None
    window = [current[i] for i, t in enumerate(times) if rising[-2] <= t <= rising[-1]]
    led_current = sum(window) / len(window) if window else None
    tim_tail = [tim[i] for i, t in enumerate(times) if t >= settle]
    tim_max = max(tim_tail) if tim_tail else None
    tim_min = min(tim_tail) if tim_tail else None
    return [
        _measurement("frequency", frequency, "Hz", 0.9, 1.1, note="基于上升沿周期"),
        _measurement("duty_cycle", duty, "%", 60.0, 75.0, note="高电平时间占周期比例"),
        _measurement("led_current", led_current, "A", 0.005, 0.015, note="最后一个周期平均电流"),
        _measurement("timing_max", tim_max, "V", 3.1, 3.6, note="定时电容峰值（约 2/3 Vcc）"),
        _measurement("timing_min", tim_min, "V", 1.4, 1.9, note="定时电容谷值（约 1/3 Vcc）"),
    ]


def _analyze_rc(case: SimulationCase, workdir: Path) -> list[Measurement]:
    rows = read_wrdata(workdir / "rc.csv")
    params = case.run_parameters
    r = float(params["r_ohm"])
    c = float(params["c_f"])
    expected_fc = 1.0 / (2.0 * math.pi * r * c)
    if len(rows) < 3:
        return [_measurement("cutoff_frequency", None, "Hz", expected_fc * 0.9, expected_fc * 1.1,
                             note="rc.csv 缺失或为空")]
    freqs = [row[0] for row in rows]
    gains = [row[1] for row in rows]
    # ngspice 的 vp() 默认以弧度输出，这里统一转换为度。
    phases = [math.degrees(row[2]) if len(row) > 2 else 0.0 for row in rows]
    dc_gain = gains[0]
    cutoff = None
    cutoff_phase = None
    for i in range(1, len(gains)):
        if gains[i - 1] > -3.0103 >= gains[i]:
            # 在 log10(f) 上线性插值
            x0, x1 = math.log10(freqs[i - 1]), math.log10(freqs[i])
            y0, y1 = gains[i - 1], gains[i]
            frac = (y0 + 3.0103) / (y0 - y1) if y0 != y1 else 0.0
            cutoff = 10 ** (x0 + frac * (x1 - x0))
            cutoff_phase = phases[i - 1] + frac * (phases[i] - phases[i - 1])
            break
    return [
        _measurement("dc_gain_db", dc_gain, "dB", -0.2, 0.2, note="低频增益"),
        _measurement("cutoff_frequency", cutoff, "Hz", expected_fc * 0.9, expected_fc * 1.1,
                     note=f"理论 fc={expected_fc:.1f}Hz（-3dB 交点）"),
        _measurement("cutoff_phase", cutoff_phase, "deg", -55.0, -35.0, note="截止频率处相位约 -45°"),
    ]


def _analyze_opamp(case: SimulationCase, workdir: Path) -> list[Measurement]:
    params = case.run_parameters
    rf = float(params["rf_ohm"])
    rg = float(params["rg_ohm"])
    vin = float(params["vin_dc_v"])
    ac_freq = float(params["ac_freq_hz"])
    expected_gain = 1.0 + rf / rg
    expected_vout = vin * expected_gain

    op_vout: float | None = None
    log_path = workdir / "ngspice.log"
    if log_path.exists():
        match = _OP_RE.search(log_path.read_text(encoding="utf-8", errors="replace"))
        if match:
            op_vout = float(match.group(1))

    rows = read_wrdata(workdir / "opamp_ac.csv")
    ac_gain = None
    if rows:
        closest = min(rows, key=lambda row: abs(row[0] - ac_freq))
        ac_gain = 10 ** (closest[1] / 20.0)
    tran = read_wrdata(workdir / "opamp_tran.csv")
    tran_vout = tran[-1][1] if tran and len(tran[-1]) > 1 else None
    return [
        _measurement("dc_output", op_vout if op_vout is not None else tran_vout, "V",
                     expected_vout * 0.95, expected_vout * 1.05,
                     note=f"理论 Vout={expected_vout:.3f}V（Vin={vin}V, G={expected_gain:.3f}）"),
        _measurement("ac_gain", ac_gain, "1", expected_gain * 0.95, expected_gain * 1.05,
                     note=f"1kHz 闭环增益，理论 {expected_gain:.3f}"),
        _measurement("transient_output", tran_vout, "V", expected_vout * 0.95, expected_vout * 1.05,
                     note="瞬态稳态输出"),
    ]


def _analyze_buck(case: SimulationCase, workdir: Path) -> list[Measurement]:
    rows = read_wrdata(workdir / "buck.csv")
    params = case.run_parameters
    target = float(params["vout_target_v"])
    if not rows:
        return [_measurement("vout_mean", None, "V", target * 0.9, target * 1.1,
                             note="buck.csv 缺失或为空")]
    times = [row[0] for row in rows]
    vout = [row[1] for row in rows]
    current = [row[2] for row in rows]
    stop = max(times)
    tail = [i for i, t in enumerate(times) if t >= stop * 0.8]
    if not tail:
        return [_measurement("vout_mean", None, "V", target * 0.9, target * 1.1,
                             note="稳态窗口为空")]
    vout_tail = [vout[i] for i in tail]
    current_tail = [current[i] for i in tail]
    vout_mean = sum(vout_tail) / len(vout_tail)
    ripple = max(vout_tail) - min(vout_tail)
    i_mean = sum(current_tail) / len(current_tail)
    i_peak = max(current_tail)
    return [
        _measurement("vout_mean", vout_mean, "V", target * 0.9, target * 1.1,
                     note=f"目标 {target:g}V，稳态平均"),
        _measurement("vout_ripple_pp", ripple, "V", 0.0, 0.05, note="稳态峰峰值纹波"),
        _measurement("inductor_current_mean", i_mean, "A", 0.35, 0.65, note="稳态平均电感电流"),
        _measurement("inductor_current_peak", i_peak, "A", 0.4, 0.8, note="稳态峰值电感电流"),
    ]


_ANALYZERS: dict[str, Callable[[SimulationCase, Path], list[Measurement]]] = {
    "spice_555_led": _analyze_555,
    "spice_rc_lowpass": _analyze_rc,
    "spice_opamp_noninverting": _analyze_opamp,
    "spice_buck_basic": _analyze_buck,
}


def analyze_case(case: SimulationCase, workdir: Path) -> list[Measurement]:
    analyzer = _ANALYZERS.get(case.case_id)
    if analyzer is None:
        return [_measurement("unsupported_case", None, "", None, None,
                             note=f"没有为 {case.case_id} 注册分析器")]
    return analyzer(case, workdir)


__all__ = ["analyze_case", "read_wrdata"]
