"""M4.3.1 九族参数计算器。

每个计算器都是纯函数式流程：
输入（需求参数 + 显式设计输入）→ 公式计算 → 参数结果 + 约束检查 + 假设/未知项。

公式依据写在各结果 ``basis`` 字段；所有取值来自 E12 标称系列（IEC 60063）。
器件相关参数（热阻、GBW、Rds(on)、Vgs(th) 等）在缺少真实器件数据时保持
``UNKNOWN``，不使用猜测值。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Mapping

from .models import ConstraintCheck, DesignInput, ParameterResult, Tolerance
from .units import e12_ceil, e12_floor, e12_nearest, e24_nearest

# ---------------------------------------------------------------- 输入/设计键
SUPPLY = "power.rails[0].voltage"
FREQUENCY = "performance.frequency"
DUTY = "performance.duty_cycle"
OUT_CURRENT = "performance.output_current"
OUT_LOAD = "io.outputs[0].load"
INPUT_RANGE = "io.inputs[0].range"
INPUT_IMPEDANCE = "io.inputs[0].source_impedance"
GAIN = "performance.gain"
BANDWIDTH = "performance.bandwidth"
CUTOFF = "performance.cutoff_frequency"
VIN = "power.input.voltage"
VIN_RANGE = "power.input.voltage_range"
VOUT = "power.output.voltage"
IOUT = "power.output.current"
THRESHOLD = "performance.threshold_voltage"
LOGIC = "control.logic_voltage"

FAMILY_555 = "timing.astable_555"
FAMILY_MV = "timing.astable_multivibrator"
FAMILY_LDO = "power.ldo_linear"
FAMILY_BUCK = "power.buck_basic"
FAMILY_NINV = "analog.opamp_non_inverting"
FAMILY_BUFFER = "analog.opamp_buffer"
FAMILY_RC = "analog.lowpass_rc"
FAMILY_CMP = "analog.comparator_threshold"
FAMILY_MOS = "switch.mosfet_low_side"


@dataclass
class CalcOutput:
    results: list[ParameterResult] = field(default_factory=list)
    constraints: list[ConstraintCheck] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    design_inputs: dict[str, float] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)


class Calc:
    """计算上下文：统一记录结果、约束、缺失、未知与假设。"""

    def __init__(self, inputs: Mapping[str, object], design: Mapping[str, DesignInput]):
        self.inputs = dict(inputs)
        self.design = dict(design)
        self.out = CalcOutput()

    # ---- 输入访问 ---------------------------------------------------
    def num(self, key: str) -> float | None:
        value = self.inputs.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value)

    def text(self, key: str) -> str | None:
        value = self.inputs.get(key)
        return value if isinstance(value, str) else None

    def rng(self, key: str) -> tuple[float, float] | None:
        value = self.inputs.get(key)
        if isinstance(value, dict) and set(value) == {"min", "max"}:
            try:
                low, high = float(value["min"]), float(value["max"])
            except (TypeError, ValueError):
                return None
            if low > high:
                return None
            return low, high
        return None

    def require(self, key: str, label: str | None = None) -> float | None:
        value = self.num(key)
        if value is None:
            self.out.missing.append(label or key)
        return value

    def design_num(self, key: str) -> float | None:
        item = self.design.get(key)
        if item is None:
            return None
        self.out.design_inputs[key] = item.value
        if item.source or item.note:
            self.out.assumptions.append(
                f"design_input {key}={item.value:g}{item.unit} source={item.source or 'UNSPECIFIED'}"
                + (f"；{item.note}" if item.note else "")
            )
        return item.value

    def design_or(self, key: str, default: float, unit: str, basis: str) -> float:
        value = self.design_num(key)
        if value is not None:
            return value
        self.out.assumptions.append(
            f"design_input {key} 未提供，按 {default:g}{unit} 规划；依据：{basis}"
        )
        self.out.design_inputs[key] = default
        return default

    # ---- 结果 -------------------------------------------------------
    def add(
        self,
        name: str,
        symbol: str,
        value: float,
        unit: str,
        formula_id: str,
        formula: str,
        basis: str,
        inputs: Mapping[str, float] | None = None,
        steps: list[str] | None = None,
        tolerance: Tolerance | None = None,
        kind: str = "TYP",
        note: str = "",
    ) -> None:
        self.out.results.append(
            ParameterResult(
                name=name,
                symbol=symbol,
                value=float(value),
                unit=unit,
                status="OK",
                kind=kind,  # type: ignore[arg-type]
                formula_id=formula_id,
                formula=formula,
                basis=basis,
                inputs={k: float(v) for k, v in (inputs or {}).items()},
                steps=list(steps or []),
                tolerance=tolerance,
                note=note,
            )
        )

    def add_range(
        self,
        name: str,
        symbol: str,
        typ: float,
        minimum: float,
        maximum: float,
        unit: str,
        formula_id: str,
        formula: str,
        basis: str,
        inputs: Mapping[str, float] | None = None,
        steps: list[str] | None = None,
        tolerance: Tolerance | None = None,
        note: str = "",
    ) -> None:
        for kind, value in (("MIN", minimum), ("TYP", typ), ("MAX", maximum)):
            self.add(
                name=name,
                symbol=symbol,
                value=value,
                unit=unit,
                formula_id=formula_id,
                formula=formula,
                basis=basis,
                inputs=inputs,
                steps=steps,
                tolerance=tolerance,
                kind=kind,
                note=note,
            )

    def unknown(self, name: str, symbol: str, unit: str, note: str, kind: str = "TYP") -> None:
        self.out.results.append(
            ParameterResult(
                name=name,
                symbol=symbol,
                value=None,
                unit=unit,
                status="UNKNOWN",
                kind=kind,  # type: ignore[arg-type]
                note=note,
            )
        )
        if name not in self.out.unknowns:
            self.out.unknowns.append(name)

    def check(
        self,
        check_id: str,
        description: str,
        passed: bool | None,
        actual: float | None = None,
        limit: float | None = None,
        unit: str = "",
        basis: str = "",
        severity: str = "HARD",
        note: str = "",
    ) -> None:
        status = "UNKNOWN" if passed is None else ("PASS" if passed else "FAIL")
        self.out.constraints.append(
            ConstraintCheck(
                check_id=check_id,
                description=description,
                status=status,  # type: ignore[arg-type]
                severity=severity,  # type: ignore[arg-type]
                actual=actual,
                limit=limit,
                unit=unit,
                basis=basis,
                note=note,
            )
        )

    def check_unknown(self, check_id: str, description: str, basis: str) -> None:
        self.out.constraints.append(
            ConstraintCheck(
                check_id=check_id,
                description=description,
                status="UNKNOWN",
                severity="HARD",
                basis=basis,
            )
        )


def _neighbors(value: float) -> list[float]:
    values = {e12_floor(value), e12_nearest(value), e12_ceil(value)}
    return sorted(values)


def _tolerance_pair(tol_pct: float, basis: str) -> Tolerance:
    return Tolerance(minus_pct=tol_pct, plus_pct=tol_pct, basis=basis)


# ---------------------------------------------------------------- 555
def calc_555(c: Calc) -> None:
    vcc = c.require(SUPPLY)
    freq = c.require(FREQUENCY)
    duty_input = c.num(DUTY)
    iout = c.num(OUT_CURRENT)
    out_type = c.text("io.outputs[0].type")
    if duty_input is None:
        duty_input = 66.7
        c.out.assumptions.append(
            "未提供占空比，按 R1=R2 的常规 66.7% 规划；若必须 50%，需要增加引导二极管，"
            "属于拓扑变更。"
        )
    if iout is None:
        iout = 0.01
        c.out.assumptions.append("未提供 LED 电流，按 10mA 典型值规划（仅用于可行性计算）。")
    if vcc is None or freq is None:
        return

    duty = duty_input / 100.0
    c.check("555.SUPPLY_RANGE", "NE555 供电 4.5–15V", 4.5 <= vcc <= 15.0, vcc, 15.0, "V",
            "TI NE555 datasheet recommended operating conditions", "HARD")
    c.check("555.FREQ_POSITIVE", "振荡频率必须大于 0", freq > 0, freq, 0.0, "Hz",
            "astable oscillator definition", "HARD")
    c.check("555.DUTY_RANGE", "标准 555 无稳态占空比必须 (50,100)%", 50.0 < duty_input < 100.0,
            duty_input, 100.0, "%",
            "t_high=ln2*(R1+R2)C, t_low=ln2*R2*C，占空比=(R1+R2)/(R1+2R2)>50%", "HARD")
    if vcc is None or freq is None or freq <= 0 or not (50.0 < duty_input < 100.0):
        return

    ratio = (2.0 * duty - 1.0) / (1.0 - duty)
    # 第一步：在 E12 组合中选 R1/R2，使占空比误差最小；同时把阻值限制在
    # 定时电容 100pF–100µF 的可用区间，避免选出 1kΩ/470nF 这类不实用组合。
    r2_low = max(1000.0, 1.44 / ((1.0 + 2.0 * ratio) * freq * 100e-6))
    r2_high = min(1.0e6, 1.44 / ((1.0 + 2.0 * ratio) * freq * 100e-12))
    r2_target = math.sqrt(r2_low * r2_high) if r2_low <= r2_high else 100000.0
    best: tuple[float, float, float, float] | None = None
    for exp in range(3, 7):
        for mantissa in (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2):
            r2_base = mantissa * (10.0**exp)
            for r1 in _neighbors(ratio * r2_base):
                for r2 in _neighbors(r2_base):
                    duty_actual = (r1 + r2) / (r1 + 2.0 * r2)
                    error = abs(duty_actual - duty)
                    distance = abs(math.log10(r2 / r2_target))
                    score = (round(error * 10.0, 9), round(distance, 9), r2, r1)
                    if best is None or score < best:
                        best = score
    assert best is not None
    _, _, r2_sel, r1_sel = best
    # 第二步：选择定时电容，使频率误差最小。
    c_calc = 1.44 / (freq * (r1_sel + 2.0 * r2_sel))
    c_candidates = _neighbors(c_calc)
    c_sel = min(c_candidates, key=lambda v: (abs(1.44 / ((r1_sel + 2.0 * r2_sel) * v) - freq), v))
    f_typ = 1.44 / ((r1_sel + 2.0 * r2_sel) * c_sel)
    duty_typ = (r1_sel + r2_sel) / (r1_sel + 2.0 * r2_sel)
    t_high = math.log(2.0) * (r1_sel + r2_sel) * c_sel
    t_low = math.log(2.0) * r2_sel * c_sel

    r_tol = c.design_or("r_tolerance_pct", 1.0, "%", "IEC 60063 E12 常用 1% 金属膜电阻")
    c_tol = c.design_or("c_tolerance_pct", 10.0, "%", "X7R 陶瓷电容典型 ±10%")
    r_basis = "NE555 datasheet astable equations (TI, 2021)"
    r_tol_obj = _tolerance_pair(r_tol, "电阻标称容差")
    c_tol_obj = _tolerance_pair(c_tol, "定时电容标称容差")

    c.add("555.r1", "R1", r1_sel, "ohm", "F555_R1",
          "R1 = ratio * R2, ratio = (2D-1)/(1-D)",
          r_basis, {"frequency": freq, "duty": duty_input},
          [f"目标占空比 D={duty_input:g}%", f"电阻比 ratio={ratio:.6g}",
           f"E12 选择 R1={r1_sel:g}Ω, R2={r2_sel:g}Ω"])
    c.add("555.r2", "R2", r2_sel, "ohm", "F555_R2",
          "R2 = 1.44 / (f * (1 + 2*ratio) * C)", r_basis,
          {"frequency": freq, "duty": duty_input},
          [f"R2={r2_sel:g}Ω（E12）"])
    c.add("555.c1", "C1", c_sel, "F", "F555_C1",
          "C1 = 1.44 / (f * (R1 + 2*R2))", r_basis,
          {"frequency": freq, "r1": r1_sel, "r2": r2_sel},
          [f"C1 计算值 {c_calc:g}F，E12 选择 {c_sel:g}F"])

    r1_min, r1_max = r1_sel * (1 - r_tol / 100.0), r1_sel * (1 + r_tol / 100.0)
    r2_min, r2_max = r2_sel * (1 - r_tol / 100.0), r2_sel * (1 + r_tol / 100.0)
    c_min, c_max = c_sel * (1 - c_tol / 100.0), c_sel * (1 + c_tol / 100.0)
    f_max = 1.44 / ((r1_min + 2.0 * r2_min) * c_min)
    f_min = 1.44 / ((r1_max + 2.0 * r2_max) * c_max)
    # 占空比的最坏角：R1 与 R2 独立取相反容差极值。
    duty_min = (r1_min + r2_max) / (r1_min + 2.0 * r2_max)
    duty_max = (r1_max + r2_min) / (r1_max + 2.0 * r2_min)
    c.add_range("555.frequency", "f", f_typ, f_min, f_max, "Hz", "F555_FREQ",
                "f = 1.44 / ((R1 + 2*R2) * C1)", r_basis,
                {"r1": r1_sel, "r2": r2_sel, "c1": c_sel},
                [f"典型频率 {f_typ:g}Hz", f"容差边界 {f_min:g}–{f_max:g}Hz"],
                Tolerance(minus_pct=(f_typ - f_min) / f_typ * 100,
                          plus_pct=(f_max - f_typ) / f_typ * 100,
                          basis="由 R/C 容差传播"))
    c.add_range("555.duty_cycle", "D", duty_typ * 100, duty_min * 100, duty_max * 100, "%",
                "F555_DUTY", "D = (R1+R2)/(R1+2R2)", r_basis,
                {"r1": r1_sel, "r2": r2_sel},
                [f"典型占空比 {duty_typ*100:.3f}%"],
                Tolerance(minus_pct=(duty_typ - duty_min) / duty_typ * 100,
                          plus_pct=(duty_max - duty_typ) / duty_typ * 100,
                          basis="由 R 容差传播"))
    c.add("555.t_high", "t_high", t_high, "s", "F555_THIGH",
          "t_high = ln2 * (R1 + R2) * C1", r_basis,
          {"r1": r1_sel, "r2": r2_sel, "c1": c_sel})
    c.add("555.t_low", "t_low", t_low, "s", "F555_TLOW",
          "t_low = ln2 * R2 * C1", r_basis,
          {"r2": r2_sel, "c1": c_sel})

    vf = c.design_or("led_vf", 2.0, "V", "红色 LED 典型正向压降 2.0V")
    vol = c.design_or("555.output_low", 0.1, "V", "NE555 输出低电平典型 0.1V @10mA")
    r3_calc = (vcc - vf - vol) / iout
    if r3_calc <= 0:
        c.check("555.LED_HEADROOM", "Vcc 必须高于 LED Vf + Vol", False, r3_calc, 0.0, "ohm",
                "LED 限流电阻必须为正", "HARD")
        return
    r3_sel = e12_nearest(r3_calc)
    i_led = (vcc - vf - vol) / r3_sel
    i_led_min = (vcc - vf * 1.1 - vol) / r3_sel
    i_led_max = (vcc - vf * 0.9 - vol) / r3_sel
    c.add("555.r3", "R3", r3_sel, "ohm", "F555_R3",
          "R3 = (Vcc - Vf - Vol) / I_LED", "LED 串联限流电阻欧姆定律",
          {"vcc": vcc, "vf": vf, "vol": vol, "iout": iout},
          [f"R3 计算值 {r3_calc:g}Ω，E12 选择 {r3_sel:g}Ω"])
    c.add_range("555.led_current", "I_LED", i_led, i_led_min, i_led_max, "A", "F555_ILED",
                "I_LED = (Vcc - Vf - Vol) / R3", "LED 串联限流电阻欧姆定律",
                {"vcc": vcc, "vf": vf, "vol": vol, "r3": r3_sel},
                [f"典型 LED 电流 {i_led*1000:.3f}mA（Vf 按 ±10% 估计边界）"])
    c.check("555.OUT_CURRENT_LIMIT", "LED 电流不得超过 NE555 输出能力 200mA",
            i_led <= 0.2, i_led, 0.2, "A", "TI NE555 datasheet output current", "HARD")
    c.check("555.FREQ_DEVIATION", "E12 取值后的实际频率与目标偏差 <=10%",
            abs(f_typ - freq) / freq <= 0.10, abs(f_typ - freq) / freq * 100, 10.0, "%",
            "工程可接受偏差（设计规则）", "SOFT",
            note=f"目标 {freq:g}Hz，实际 {f_typ:g}Hz")
    if out_type is not None and "LED" not in out_type.upper():
        c.check("555.OUTPUT_TYPE", "输出类型必须为 LED", False, 0.0, 1.0, "",
                "复现案例约束", "HARD")
    c.out.limitations.append("555 参数计算假设理想 NE555 阈值（1/3 Vcc、2/3 Vcc），未包含温度漂移。")
    c.out.limitations.append("R1/R2/C1 为 E12 标称值选择，实际精度取决于器件容差。")


# ---------------------------------------------------------------- 分立多谐
def calc_multivibrator(c: Calc) -> None:
    vcc = c.require(SUPPLY)
    freq = c.require(FREQUENCY)
    iout = c.num(OUT_CURRENT) or 0.01
    if c.num(OUT_CURRENT) is None:
        c.out.assumptions.append("未提供 LED 电流，按 10mA 典型值规划。")
    if vcc is None or freq is None:
        return
    c.check("MV.SUPPLY_RANGE", "分立多谐振荡器供电 3–15V", 3.0 <= vcc <= 15.0, vcc, 15.0, "V",
            "BJT 小信号工作范围（设计规则）", "HARD")
    c.check("MV.FREQ_POSITIVE", "振荡频率必须大于 0", freq > 0, freq, 0.0, "Hz",
            "astable oscillator definition", "HARD")
    if freq <= 0:
        return
    vf = c.design_or("led_vf", 2.0, "V", "红色 LED 典型正向压降 2.0V")
    vce_sat = c.design_or("bjt_vce_sat", 0.2, "V", "小信号 BJT 饱和压降典型 0.2V")
    hfe_min = c.design_or("bjt_hfe_min", 50.0, "1", "通用 NPN 小信号管 hFE 最小值")
    r_tol = c.design_or("r_tolerance_pct", 1.0, "%", "E12 1% 电阻")
    c_tol = c.design_or("c_tolerance_pct", 10.0, "%", "X7R 陶瓷电容 ±10%")

    rc_calc = (vcc - vf - vce_sat) / iout
    if rc_calc <= 0:
        c.check("MV.COLLECTOR_HEADROOM", "Vcc 必须高于 LED Vf + Vce(sat)", False, rc_calc, 0.0,
                "ohm", "集电极电阻必须为正", "HARD")
        return
    rc = e12_nearest(rc_calc)
    # R_B 在 [R_C, hFE/2*R_C] 内扫描，与 C 联合选择，使实际频率误差最小。
    best: tuple[float, float, float] | None = None
    for exp in range(2, 5):
        for mantissa in (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2):
            rb_candidate = mantissa * (10.0**exp)
            if rb_candidate < rc or rb_candidate > hfe_min / 2.0 * rc:
                continue
            c_calc = 1.0 / (1.38 * freq * rb_candidate)
            for c_candidate in _neighbors(c_calc):
                f_actual = 1.0 / (1.38 * rb_candidate * c_candidate)
                score = (round(abs(f_actual - freq) / freq, 9),
                         round(abs(rb_candidate - 10.0 * rc) / rc, 9), rb_candidate)
                if best is None or score < best:
                    best = score
    if best is None:
        rb = e12_nearest(10.0 * rc)
        c_calc = 1.0 / (1.38 * freq * rb)
        c1 = min(_neighbors(c_calc), key=lambda v: (abs(1.0 / (1.38 * rb * v) - freq), v))
    else:
        _, _, rb = best
        c_calc = 1.0 / (1.38 * freq * rb)
        c1 = min(_neighbors(c_calc), key=lambda v: (abs(1.0 / (1.38 * rb * v) - freq), v))
    f_typ = 1.0 / (1.38 * rb * c1)
    r_tol_obj = _tolerance_pair(r_tol, "电阻标称容差")
    c_tol_obj = _tolerance_pair(c_tol, "定时电容标称容差")
    f_min = 1.0 / (1.38 * rb * (1 + r_tol / 100) * c1 * (1 + c_tol / 100))
    f_max = 1.0 / (1.38 * rb * (1 - r_tol / 100) * c1 * (1 - c_tol / 100))
    ic = (vcc - vf - vce_sat) / rc
    ib = (vcc - 0.7) / rb
    forced_beta = ic / ib if ib > 0 else None

    c.add("mv.rb", "R_B", rb, "ohm", "FMV_RB",
          "R_B 在 [R_C, hFE/2*R_C] 内与 C 联合选择", "BJT 饱和设计规则（Sedra/Smith）",
          {"rc": rc}, [f"R_C={rc:g}Ω，选择 R_B={rb:g}Ω 以匹配频率"])
    c.add("mv.rc", "R_C", rc, "ohm", "FMV_RC",
          "R_C = (Vcc - Vf - Vce_sat) / I_LED", "LED 集电极负载欧姆定律",
          {"vcc": vcc, "vf": vf, "vce_sat": vce_sat, "iout": iout},
          [f"R_C 计算值 {rc_calc:g}Ω，E12 选择 {rc:g}Ω"])
    c.add("mv.c1", "C1", c1, "F", "FMV_C1",
          "C1 = 1 / (1.38 * f * R_B)", "对称无稳态多谐振荡器 T≈1.38*R_B*C",
          {"frequency": freq, "rb": rb}, [f"C1 计算值 {c_calc:g}F，E12 选择 {c1:g}F"])
    c.add_range("mv.frequency", "f", f_typ, f_min, f_max, "Hz", "FMV_FREQ",
                "f = 1 / (1.38 * R_B * C)", "对称无稳态多谐振荡器 T≈1.38*R_B*C",
                {"rb": rb, "c1": c1}, [f"典型 {f_typ:g}Hz，容差边界 {f_min:g}–{f_max:g}Hz"],
                Tolerance(minus_pct=(f_typ - f_min) / f_typ * 100,
                          plus_pct=(f_max - f_typ) / f_typ * 100,
                          basis="由 R/C 容差传播"))
    c.add("mv.collector_current", "I_C", ic, "A", "FMV_IC",
          "I_C = (Vcc - Vf - Vce_sat) / R_C", "LED 集电极负载欧姆定律",
          {"vcc": vcc, "vf": vf, "vce_sat": vce_sat, "rc": rc})
    c.add("mv.base_current", "I_B", ib, "A", "FMV_IB",
          "I_B ≈ (Vcc - Vbe) / R_B", "BJT 基极驱动欧姆定律（Vbe≈0.7V）",
          {"vcc": vcc, "rb": rb})
    if forced_beta is not None:
        c.add("mv.forced_beta", "β_forced", forced_beta, "1", "FMV_BETA",
              "β_forced = I_C / I_B", "BJT 饱和驱动设计规则",
              {"ic": ic, "ib": ib})
        c.check("MV.SATURATION", "强制 β 必须低于 hFE(min)/2 以保证饱和",
                forced_beta <= hfe_min / 2.0, forced_beta, hfe_min / 2.0, "1",
                "BJT 饱和设计规则", "HARD")
    c.check("MV.FREQ_DEVIATION", "E12 取值后的实际频率与目标偏差 <=10%",
            abs(f_typ - freq) / freq <= 0.10, abs(f_typ - freq) / freq * 100, 10.0, "%",
            "工程可接受偏差（设计规则）", "SOFT",
            note=f"目标 {freq:g}Hz，实际 {f_typ:g}Hz")
    c.out.limitations.append("分立多谐振荡器为对称近似：假设两管、两电容参数一致，占空比约 50%。")
    c.out.limitations.append("未计算 BJT 存储时间与温度对频率的影响。")


# ---------------------------------------------------------------- LDO
def calc_ldo(c: Calc) -> None:
    bounds = c.rng(VIN_RANGE)
    vin_nominal = c.num(VIN)
    vout = c.require(VOUT)
    iout = c.require(IOUT)
    if bounds is None and vin_nominal is not None:
        bounds = (vin_nominal, vin_nominal)
    if bounds is None:
        c.out.missing.append(VIN_RANGE)
    if vout is None or iout is None:
        return
    c.check("LDO.VOUT_POSITIVE", "输出电压必须大于 0", vout > 0, vout, 0.0, "V",
            "线性稳压器定义", "HARD")
    c.check("LDO.IOUT_POSITIVE", "输出电流必须大于 0", iout > 0, iout, 0.0, "A",
            "线性稳压器定义", "HARD")
    if bounds is None:
        return
    vin_min, vin_max = bounds
    vin_typ = (vin_min + vin_max) / 2.0
    c.check("LDO.HEADROOM", "Vin(min) 必须大于 Vout", vin_min > vout, vin_min, vout, "V",
            "线性稳压器压差要求", "HARD")
    if vin_min <= vout:
        return
    p_typ = (vin_typ - vout) * iout
    p_max = (vin_max - vout) * iout
    p_min = (vin_min - vout) * iout
    eff_typ = vout / vin_typ
    eff_min = vout / vin_max
    eff_max = vout / vin_min
    headroom = vin_min - vout
    basis_p = "P_diss = (Vin - Vout) * Iout（线性稳压器功耗定义）"
    c.add_range("ldo.power_dissipation", "P_diss", p_typ, p_min, p_max, "W", "FLDO_PDISS",
                "P_diss = (Vin - Vout) * Iout", basis_p,
                {"vin_min": vin_min, "vin_typ": vin_typ, "vin_max": vin_max,
                 "vout": vout, "iout": iout},
                [f"P_typ={p_typ:g}W，P_max={p_max:g}W（按 Vin(max)）"])
    c.add_range("ldo.efficiency", "η", eff_typ * 100, eff_min * 100, eff_max * 100, "%",
                "FLDO_EFF", "η = Vout / Vin", "线性稳压器效率上界",
                {"vin_min": vin_min, "vin_typ": vin_typ, "vin_max": vin_max, "vout": vout},
                [f"η_typ={eff_typ*100:.2f}%，η_min={eff_min*100:.2f}%"])
    c.add("ldo.headroom", "V_headroom", headroom, "V", "FLDO_HEADROOM",
          "V_headroom = Vin(min) - Vout", "线性稳压器压差要求",
          {"vin_min": vin_min, "vout": vout})
    dropout = c.design_num("ldo.dropout_max")
    if dropout is not None:
        c.check("LDO.DROPOUT", "Vin(min)-Vout 必须大于器件最大压差", headroom >= dropout,
                headroom, dropout, "V", "器件 datasheet dropout voltage", "HARD")
    else:
        c.check_unknown("LDO.DROPOUT", "压差余量是否满足器件要求（缺 dropout 数据）",
                        "需要 M4.3.2 选型后的真实 dropout 参数")
    rth = c.design_num("ldo.rth_ja")
    ta = c.design_num("ldo.ta")
    if rth is not None and ta is not None:
        tj = ta + p_max * rth
        c.add("ldo.junction_temp", "T_j", tj, "°C", "FLDO_TJ",
              "T_j = T_a + P_diss(max) * RthJA", "热阻模型（datasheet RthJA）",
              {"ta": ta, "p_max": p_max, "rth_ja": rth},
              [f"T_j={tj:.2f}°C（Ta={ta:g}°C, RthJA={rth:g}°C/W）"])
        c.check("LDO.TJ_LIMIT", "结温不得超过 125°C", tj <= 125.0, tj, 125.0, "°C",
                "器件 datasheet 最大结温", "HARD")
    else:
        c.unknown("ldo.junction_temp", "T_j", "°C",
                  "缺少 RthJA 或环境温度，无法计算结温；需 M4.3.2 真实器件数据。")
        c.check_unknown("LDO.TJ_LIMIT", "结温是否在 125°C 以内（缺热阻数据）",
                        "需要 M4.3.2 选型后的 RthJA/Ta")
    c.out.limitations.append("LDO 功耗按理想线性模型计算，未包含静态电流与温度系数。")
    c.out.limitations.append("热设计结论依赖封装与 PCB 铜箔面积，RthJA 需按实际布局修正。")


# ---------------------------------------------------------------- Buck
def calc_buck(c: Calc) -> None:
    bounds = c.rng(VIN_RANGE)
    vin_nominal = c.num(VIN)
    vout = c.require(VOUT)
    iout = c.require(IOUT)
    if bounds is None and vin_nominal is not None:
        bounds = (vin_nominal, vin_nominal)
    if bounds is None:
        c.out.missing.append(VIN_RANGE)
    if vout is None or iout is None:
        return
    c.check("BUCK.VOUT_POSITIVE", "输出电压必须大于 0", vout > 0, vout, 0.0, "V",
            "Buck 变换器定义", "HARD")
    c.check("BUCK.IOUT_POSITIVE", "输出电流必须大于 0", iout > 0, iout, 0.0, "A",
            "Buck 变换器定义", "HARD")
    if bounds is None or vout <= 0 or iout <= 0:
        return
    vin_min, vin_max = bounds
    c.check("BUCK.STEP_DOWN", "Vin(min) 必须大于 Vout", vin_min > vout, vin_min, vout, "V",
            "Buck 只能降压", "HARD")
    if vin_min <= vout:
        return
    d_max = vout / vin_min
    d_min = vout / vin_max
    c.check("BUCK.DUTY_LIMIT", "Vin(min) 时理想占空比 <= 0.95", d_max <= 0.95, d_max, 0.95, "1",
            "基础 Buck 合理占空比上限", "HARD")
    if d_max > 0.95:
        return
    fsw = c.design_or("buck.fsw", 500000.0, "Hz", "常用异步 Buck 开关频率 500kHz")
    ripple_ratio = c.design_or("buck.ripple_ratio", 0.30, "1", "电感纹波电流取输出电流的 30%")
    vout_ripple_pct = c.design_or("buck.vout_ripple_pct", 1.0, "%", "输出纹波取输出电压的 1%")
    l_tol = c.design_or("l_tolerance_pct", 20.0, "%", "功率电感典型 ±20%")
    c_tol = c.design_or("c_tolerance_pct", 20.0, "%", "陶瓷输出电容典型 ±20%")
    fsw_tol = c.design_or("buck.fsw_tolerance_pct", 20.0, "%", "Buck IC 振荡频率典型容差")

    delta_il = ripple_ratio * iout
    l_calc = vout * (1.0 - d_max) / (fsw * delta_il)
    l_sel = e12_ceil(l_calc)
    delta_il_actual = vout * (1.0 - d_max) / (fsw * l_sel)
    v_ripple = vout * vout_ripple_pct / 100.0
    cout_calc = delta_il_actual / (8.0 * fsw * v_ripple)
    cout_sel = e12_ceil(cout_calc)
    i_peak = iout + delta_il_actual / 2.0
    i_valley = iout - delta_il_actual / 2.0
    p_out = vout * iout
    basis = "Erickson & Maksimovic, Fundamentals of Power Electronics, Buck 设计公式"

    c.add("buck.duty_max", "D_max", d_max, "1", "FBUCK_DMAX",
          "D_max = Vout / Vin(min)", basis,
          {"vout": vout, "vin_min": vin_min}, [f"D_max={d_max:.4f}"])
    c.add("buck.duty_min", "D_min", d_min, "1", "FBUCK_DMIN",
          "D_min = Vout / Vin(max)", basis,
          {"vout": vout, "vin_max": vin_max}, [f"D_min={d_min:.4f}"])
    c.add("buck.fsw", "f_sw", fsw, "Hz", "FBUCK_FSW",
          "f_sw = 设计输入（默认 500kHz）", "Buck IC 开关频率设计输入",
          {"fsw": fsw}, [f"开关频率 {fsw/1000:.1f}kHz"])
    c.add("buck.inductance", "L", l_sel, "H", "FBUCK_L",
          "L = Vout * (1-D_max) / (f_sw * ΔI_L)", basis,
          {"vout": vout, "d_max": d_max, "fsw": fsw, "delta_il": delta_il},
          [f"L 计算值 {l_calc*1e6:.3f}µH，E12 向上取 {l_sel*1e6:.3f}µH"])
    c.add("buck.inductor_ripple", "ΔI_L", delta_il_actual, "A", "FBUCK_RIPPLE",
          "ΔI_L = Vout * (1-D_max) / (f_sw * L)", basis,
          {"vout": vout, "d_max": d_max, "fsw": fsw, "l": l_sel},
          [f"实际纹波电流 {delta_il_actual:.4f}A"])
    c.add_range("buck.inductor_ripple_range", "ΔI_L", delta_il_actual,
                vout * (1 - d_max) / (fsw * (1 + fsw_tol / 100) * l_sel * (1 + l_tol / 100)),
                vout * (1 - d_max) / (fsw * (1 - fsw_tol / 100) * l_sel * (1 - l_tol / 100)),
                "A", "FBUCK_RIPPLE_TOL", "ΔI_L = Vout*(1-D)/(f_sw*L)",
                basis, {"vout": vout, "d_max": d_max, "fsw": fsw, "l": l_sel},
                [f"纹波边界 {delta_il_actual:.4f}A（f_sw/L 容差传播）"],
                Tolerance(minus_pct=fsw_tol + l_tol, plus_pct=fsw_tol + l_tol,
                          basis="f_sw 与 L 容差上界"))
    c.add("buck.output_capacitance", "C_out", cout_sel, "F", "FBUCK_COUT",
          "C_out = ΔI_L / (8 * f_sw * ΔV_out)", basis,
          {"delta_il": delta_il_actual, "fsw": fsw, "v_ripple": v_ripple},
          [f"C_out 计算值 {cout_calc*1e6:.3f}µF，E12 向上取 {cout_sel*1e6:.3f}µF"])
    c.add("buck.peak_current", "I_peak", i_peak, "A", "FBUCK_IPEAK",
          "I_peak = Iout + ΔI_L/2", basis,
          {"iout": iout, "delta_il": delta_il_actual}, [f"峰值电流 {i_peak:.4f}A"])
    c.add("buck.valley_current", "I_valley", i_valley, "A", "FBUCK_IVALLEY",
          "I_valley = Iout - ΔI_L/2", basis,
          {"iout": iout, "delta_il": delta_il_actual}, [f"谷值电流 {i_valley:.4f}A"])
    c.add("buck.output_power", "P_out", p_out, "W", "FBUCK_POUT",
          "P_out = Vout * Iout", "输出功率定义", {"vout": vout, "iout": iout})
    c.check("BUCK.CCM", "电感电流必须连续（I_valley > 0）", i_valley > 0, i_valley, 0.0, "A",
            "CCM 工作模式要求", "SOFT")
    c.out.limitations.append("Buck 效率与损耗需要真实器件（Rds(on)、二极管 Vf、电感 DCR）计算，M4.3.1 不给出效率。")
    c.out.limitations.append("输出电容按理想纹波公式估算，未包含 ESR 与环路稳定性。")


# ---------------------------------------------------------------- 运放非反相
def calc_opamp_non_inverting(c: Calc) -> None:
    vcc = c.require(SUPPLY)
    gain = c.require(GAIN)
    bounds = c.rng(INPUT_RANGE)
    if bounds is None:
        c.out.missing.append(INPUT_RANGE)
    if vcc is None or gain is None:
        return
    c.check("NINV.GAIN_MIN", "非反相放大增益必须 >= 1", gain >= 1.0, gain, 1.0, "1",
            "G = 1 + Rf/Rg", "HARD")
    if gain < 1.0:
        return
    rg = c.design_or("opamp.rg", 10000.0, "ohm", "常用 10kΩ 反馈网络阻抗")
    r_tol = c.design_or("r_tolerance_pct", 1.0, "%", "E24 1% 电阻")
    rf_calc = (gain - 1.0) * rg
    rf = e24_nearest(rf_calc) if rf_calc > 0 else 0.0
    gain_typ = 1.0 + rf / rg
    gain_min = 1.0 + rf * (1 - r_tol / 100.0) / (rg * (1 + r_tol / 100.0))
    gain_max = 1.0 + rf * (1 + r_tol / 100.0) / (rg * (1 - r_tol / 100.0))
    basis = "Sedra/Smith, Microelectronic Circuits: G = 1 + Rf/Rg"
    c.add("nin.v.rg", "Rg", rg, "ohm", "FNINV_RG",
          "Rg = 设计输入（默认 10kΩ）", basis, {"rg": rg})
    c.add("nin.v.rf", "Rf", rf, "ohm", "FNINV_RF",
          "Rf = (G - 1) * Rg", basis,
          {"gain": gain, "rg": rg}, [f"Rf 计算值 {rf_calc:g}Ω，E12 选择 {rf:g}Ω"])
    c.add_range("nin.v.gain", "G", gain_typ, gain_min, gain_max, "1", "FNINV_GAIN",
                "G = 1 + Rf/Rg", basis,
                {"rf": rf, "rg": rg}, [f"目标增益 {gain:g}，实际 {gain_typ:.4f}"],
                Tolerance(minus_pct=abs(gain_typ - gain_min) / gain_typ * 100,
                          plus_pct=abs(gain_max - gain_typ) / gain_typ * 100,
                          basis="由 Rf/Rg 容差传播"))
    c.check("NINV.GAIN_ERROR", "E12 取值后的增益误差 <= 5%",
            abs(gain_typ - gain) / gain <= 0.05, abs(gain_typ - gain) / gain * 100, 5.0, "%",
            "工程可接受增益误差", "SOFT",
            note=f"目标 {gain:g}，实际 {gain_typ:.4f}")
    if bounds is not None:
        low, high = bounds
        c.check("NINV.INPUT_RAIL", "单电源输入范围必须在 0..Vcc 内",
                low >= 0 and high <= vcc, high, vcc, "V",
                "单电源运放输入共模范围", "HARD")
        vout_max = high * gain_typ
        c.add("nin.v.vout_max", "V_out,max", vout_max, "V", "FNINV_VOUTMAX",
              "V_out,max = Vin(max) * G", basis,
              {"vin_max": high, "gain": gain_typ})
        c.check("NINV.OUTPUT_RAIL", "最大输出不得超过 Vcc", vout_max <= vcc, vout_max, vcc, "V",
                "单电源运放输出摆幅上界", "HARD")
        headroom = c.design_num("opamp.output_headroom")
        if headroom is not None:
            c.check("NINV.OUTPUT_HEADROOM", "输出必须低于 Vcc-headroom",
                    vout_max <= vcc - headroom, vout_max, vcc - headroom, "V",
                    "器件 datasheet 输出摆幅", "HARD")
        else:
            c.check_unknown("NINV.OUTPUT_HEADROOM", "输出摆幅是否满足器件 headroom（缺器件数据）",
                            "需要 M4.3.2 选型后的输出摆幅参数")
        load = c.num(OUT_LOAD)
        if load:
            i_load = vout_max / load
            c.add("nin.v.load_current", "I_load", i_load, "A", "FNINV_ILOAD",
                  "I_load = Vout,max / R_load", "欧姆定律", {"vout_max": vout_max, "load": load})
    bw = c.num(BANDWIDTH)
    if bw is not None:
        gbw_req = gain_typ * bw
        c.add("nin.v.gbw_required", "GBW_req", gbw_req, "Hz", "FNINV_GBW",
              "GBW_req = G * f_signal(max)", "运放增益带宽积定义",
              {"gain": gain_typ, "bandwidth": bw}, [f"所需 GBW {gbw_req/1e6:.3f}MHz"])
        device_gbw = c.design_num("opamp.gbw")
        if device_gbw is not None:
            c.check("NINV.GBW", "器件 GBW 必须大于所需 GBW", device_gbw >= gbw_req,
                    device_gbw, gbw_req, "Hz", "器件 datasheet GBW", "HARD")
        else:
            c.check_unknown("NINV.GBW", "器件 GBW 是否满足（缺器件数据）",
                            "需要 M4.3.2 选型后的 GBW 参数")
    c.out.limitations.append("运放计算假设理想运放，未包含输入失调电压、偏置电流与压摆率。")


# ---------------------------------------------------------------- 电压跟随器
def calc_opamp_buffer(c: Calc) -> None:
    vcc = c.require(SUPPLY)
    bounds = c.rng(INPUT_RANGE)
    if bounds is None:
        c.out.missing.append(INPUT_RANGE)
    if vcc is None or bounds is None:
        return
    low, high = bounds
    basis = "单位增益缓冲：Vout = Vin"
    c.check("BUF.INPUT_RAIL", "单电源输入范围必须在 0..Vcc 内", low >= 0 and high <= vcc, high, vcc,
            "V", "单电源运放输入共模范围", "HARD")
    c.add("buf.gain", "G", 1.0, "1", "FBUF_GAIN", "G = 1（单位增益）", basis,
          {}, ["单位增益反馈：输出直接接反相输入端"])
    c.add("buf.vout_max", "V_out,max", high, "V", "FBUF_VOUTMAX",
          "Vout,max = Vin,max", basis, {"vin_max": high})
    c.check("BUF.OUTPUT_RAIL", "最大输出不得超过 Vcc", high <= vcc, high, vcc, "V",
            "单电源运放输出摆幅上界", "HARD")
    headroom = c.design_num("opamp.output_headroom")
    if headroom is not None:
        c.check("BUF.OUTPUT_HEADROOM", "输出必须低于 Vcc-headroom", high <= vcc - headroom,
                high, vcc - headroom, "V", "器件 datasheet 输出摆幅", "HARD")
    else:
        c.check_unknown("BUF.OUTPUT_HEADROOM", "输出摆幅是否满足器件 headroom（缺器件数据）",
                        "需要 M4.3.2 选型后的输出摆幅参数")
    load = c.num(OUT_LOAD)
    if load:
        i_load = high / load
        c.add("buf.load_current", "I_load", i_load, "A", "FBUF_ILOAD",
              "I_load = Vout,max / R_load", "欧姆定律", {"vout_max": high, "load": load})
    bw = c.num(BANDWIDTH)
    if bw is not None:
        c.add("buf.bandwidth_required", "BW_req", bw, "Hz", "FBUF_BW",
              "单位增益时 BW_req = f_signal(max)", "运放带宽定义", {"bandwidth": bw})
        device_gbw = c.design_num("opamp.gbw")
        if device_gbw is not None:
            c.check("BUF.GBW", "器件 GBW 必须大于信号带宽", device_gbw >= bw, device_gbw, bw, "Hz",
                    "器件 datasheet GBW", "HARD")
        else:
            c.check_unknown("BUF.GBW", "器件 GBW 是否满足（缺器件数据）",
                            "需要 M4.3.2 选型后的 GBW 参数")
    c.out.limitations.append("跟随器计算假设理想运放，未包含失调、偏置电流与容性负载稳定性。")


# ---------------------------------------------------------------- RC 低通
def calc_lowpass(c: Calc) -> None:
    fc = c.require(CUTOFF)
    rs = c.require(INPUT_IMPEDANCE)
    rl = c.require(OUT_LOAD)
    if fc is None or rs is None or rl is None:
        return
    c.check("RC.FC_POSITIVE", "截止频率必须大于 0", fc > 0, fc, 0.0, "Hz",
            "一阶 RC 低通定义", "HARD")
    c.check("RC.IMPEDANCE_POSITIVE", "源阻抗与负载必须大于 0", rs > 0 and rl > 0, rl, 0.0, "ohm",
            "无源 RC 网络定义", "HARD")
    if fc <= 0 or rs <= 0 or rl <= 0:
        return
    r_min = 10.0 * rs
    r_max = rl / 10.0
    feasible = r_min <= r_max
    c.check("RC.IMPEDANCE_FEASIBLE", "必须存在同时满足源阻抗与负载误差的 R",
            feasible, r_max, r_min, "ohm",
            "R>=10*Rs（源误差<=9.1%），R<=Rl/10（负载误差<=9.1%）", "HARD")
    if not feasible:
        return
    in_range = [v for v in _neighbors(math.sqrt(r_min * r_max)) if r_min <= v <= r_max]
    if not in_range:
        c.check("RC.E12_FEASIBLE", "E12 标称电阻必须落在可行区间内", False, r_min, r_max, "ohm",
                "IEC 60063 E12 取值", "HARD")
        return
    r_sel = in_range[0]
    c_calc = 1.0 / (2.0 * math.pi * fc * r_sel)
    c_sel = min(_neighbors(c_calc), key=lambda v: (abs(1.0 / (2.0 * math.pi * r_sel * v) - fc), v))
    fc_typ = 1.0 / (2.0 * math.pi * r_sel * c_sel)
    tau = r_sel * c_sel
    r_tol = c.design_or("r_tolerance_pct", 1.0, "%", "E12 1% 电阻")
    c_tol = c.design_or("c_tolerance_pct", 10.0, "%", "X7R 陶瓷电容 ±10%")
    fc_min = 1.0 / (2.0 * math.pi * r_sel * (1 + r_tol / 100) * c_sel * (1 + c_tol / 100))
    fc_max = 1.0 / (2.0 * math.pi * r_sel * (1 - r_tol / 100) * c_sel * (1 - c_tol / 100))
    fc_loaded = (1.0 + r_sel / rl) * fc_typ
    dc_gain = rl / (r_sel + rl)
    loading_error = (fc_loaded - fc_typ) / fc_typ * 100.0
    basis = "一阶 RC 低通：fc = 1/(2πRC), τ = RC"
    c.add("rc.r1", "R", r_sel, "ohm", "FRC_R",
          "R 取 10*Rs 与 Rl/10 之间的 E12 值", basis,
          {"rs": rs, "rl": rl},
          [f"R 允许范围 [{r_min:g},{r_max:g}]Ω，选择 {r_sel:g}Ω"])
    c.add("rc.c1", "C", c_sel, "F", "FRC_C",
          "C = 1/(2π*fc*R)", basis,
          {"fc": fc, "r": r_sel}, [f"C 计算值 {c_calc*1e9:.3f}nF，E12 选择 {c_sel*1e9:.3f}nF"])
    c.add_range("rc.cutoff", "f_c", fc_typ, fc_min, fc_max, "Hz", "FRC_FC",
                "f_c = 1/(2πRC)", basis,
                {"r": r_sel, "c": c_sel},
                [f"典型 {fc_typ:g}Hz，容差边界 {fc_min:g}–{fc_max:g}Hz"],
                Tolerance(minus_pct=(fc_typ - fc_min) / fc_typ * 100,
                          plus_pct=(fc_max - fc_typ) / fc_typ * 100,
                          basis="由 R/C 容差传播"))
    c.add("rc.time_constant", "τ", tau, "s", "FRC_TAU", "τ = R*C", basis,
          {"r": r_sel, "c": c_sel})
    c.add("rc.loaded_cutoff", "f_c,loaded", fc_loaded, "Hz", "FRC_FC_LOADED",
          "f_c,loaded = (1 + R/Rl) * f_c", "负载对无源 RC 的极点搬移",
          {"r": r_sel, "rl": rl, "fc": fc_typ},
          [f"负载后截止频率 {fc_loaded:g}Hz（+{loading_error:.2f}%）"])
    c.add("rc.dc_gain", "A_dc", dc_gain, "1", "FRC_DCGAIN",
          "A_dc = Rl / (R + Rl)", "无源分压",
          {"r": r_sel, "rl": rl})
    c.check("RC.LOADING_ERROR", "负载引起的截止频率偏移 <=10%", loading_error <= 10.0,
            loading_error, 10.0, "%", "无源 RC 加载误差设计规则", "SOFT")
    c.check("RC.FC_DEVIATION", "E12 取值后的截止频率偏差 <=10%",
            abs(fc_typ - fc) / fc <= 0.10, abs(fc_typ - fc) / fc * 100, 10.0, "%",
            "工程可接受偏差", "SOFT", note=f"目标 {fc:g}Hz，实际 {fc_typ:g}Hz")
    c.out.limitations.append("RC 低通假设源为理想电压源串 Rs，负载为纯电阻；未包含寄生参数。")


# ---------------------------------------------------------------- 比较器
def calc_comparator(c: Calc) -> None:
    vcc = c.require(SUPPLY)
    vth = c.require(THRESHOLD)
    bounds = c.rng(INPUT_RANGE)
    if vcc is None or vth is None:
        return
    c.check("CMP.THRESHOLD_RANGE", "阈值必须满足 0 < Vth < Vcc", 0.0 < vth < vcc, vth, vcc, "V",
            "单电源比较器输入范围", "HARD")
    if not (0.0 < vth < vcc):
        return
    r_total = c.design_or("comparator.r_total", 100000.0, "ohm", "常用 100kΩ 分压总阻值")
    r_tol = c.design_or("r_tolerance_pct", 1.0, "%", "E24 1% 电阻")
    k = vth / vcc
    # 在 E24 中联合选择 R1/R2，使分压比误差最小（而不是只对单个电阻取整）。
    best: tuple[float, float, float, float] | None = None
    for exp in range(2, 6):
        for mantissa in (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2, 9.1):
            base = mantissa * (10.0**exp)
            for r2 in _neighbors(base * k):
                for r1 in _neighbors(base * (1.0 - k)):
                    ratio = r2 / (r1 + r2)
                    score = (round(abs(ratio - k), 9), round(abs(r1 + r2 - r_total), 3), r1, r2)
                    if best is None or score < best:
                        best = score
    assert best is not None
    _, _, r1, r2 = best
    vth_typ = vcc * r2 / (r1 + r2)
    vth_min = vcc * r2 * (1 - r_tol / 100) / (
        r1 * (1 + r_tol / 100) + r2 * (1 - r_tol / 100)
    )
    vth_max = vcc * r2 * (1 + r_tol / 100) / (
        r1 * (1 - r_tol / 100) + r2 * (1 + r_tol / 100)
    )
    basis = "电阻分压：Vth = Vcc * R2/(R1+R2)"
    c.add("cmp.r1", "R1", r1, "ohm", "FCMP_R1",
          "R1 与 R2 按 E24 联合选择以满足分压比", basis, {"r_total": r_total, "r2": r2})
    c.add("cmp.r2", "R2", r2, "ohm", "FCMP_R2",
          "R2/(R1+R2) = Vth/Vcc", basis,
          {"vth": vth, "vcc": vcc, "r_total": r_total},
          [f"目标分压比 {k:.6f}，E24 选择 R1={r1:g}Ω, R2={r2:g}Ω"])
    c.add_range("cmp.threshold", "V_th", vth_typ, vth_min, vth_max, "V", "FCMP_VTH",
                "V_th = Vcc * R2/(R1+R2)", basis,
                {"r1": r1, "r2": r2, "vcc": vcc},
                [f"目标 {vth:g}V，实际 {vth_typ:.4f}V"],
                Tolerance(minus_pct=abs(vth_typ - vth_min) / vth_typ * 100,
                          plus_pct=abs(vth_max - vth_typ) / vth_typ * 100,
                          basis="由 R1/R2 容差传播"))
    c.check("CMP.THRESHOLD_ERROR", "E24 取值后的阈值误差 <= 5%",
            abs(vth_typ - vth) / vth <= 0.05, abs(vth_typ - vth) / vth * 100, 5.0, "%",
            "工程可接受阈值误差", "SOFT", note=f"目标 {vth:g}V，实际 {vth_typ:.4f}V")
    if bounds is not None:
        low, high = bounds
        c.check("CMP.INPUT_RAIL", "输入范围必须在 0..Vcc 内", low >= 0 and high <= vcc, high, vcc,
                "V", "单电源比较器输入范围", "HARD")
        c.check("CMP.THRESHOLD_IN_RANGE", "阈值应位于输入信号范围内",
                low <= vth_typ <= high, vth_typ, high, "V", "比较器功能要求", "SOFT")
    output_current = c.num(OUT_CURRENT)
    if output_current:
        r3_calc = (vcc - 0.4) / output_current
        r3 = e12_nearest(r3_calc)
        i_pull = (vcc - 0.4) / r3
        c.add("cmp.r3", "R3", r3, "ohm", "FCMP_R3",
              "R3 = (Vcc - Vol) / I_pullup", "开漏上拉电阻欧姆定律",
              {"vcc": vcc, "iout": output_current})
        c.add("cmp.pullup_current", "I_pull", i_pull, "A", "FCMP_IPULL",
              "I_pull = (Vcc - Vol) / R3", "开漏上拉电阻欧姆定律",
              {"vcc": vcc, "r3": r3})
    c.out.limitations.append("比较器计算未包含输入失调电压、迟滞与响应时间，需要 M4.3.2 器件核验。")


# ---------------------------------------------------------------- MOSFET 低边
def calc_mosfet(c: Calc) -> None:
    vcc = c.require(SUPPLY)
    iout = c.require(OUT_CURRENT)
    vlogic = c.require(LOGIC)
    if vcc is None or iout is None or vlogic is None:
        return
    c.check("MOS.CURRENT_POSITIVE", "负载电流必须大于 0", iout > 0, iout, 0.0, "A",
            "MOSFET 开关定义", "HARD")
    c.check("MOS.LOGIC_POSITIVE", "控制电平必须大于 0", vlogic > 0, vlogic, 0.0, "V",
            "栅极驱动定义", "HARD")
    if iout <= 0 or vlogic <= 0:
        return
    p_load = vcc * iout
    r_load = vcc / iout
    r_loss_target = 0.05 * p_load
    rds_max = r_loss_target / (iout * iout)
    r_gate = c.design_or("mosfet.r_gate", 100.0, "ohm", "常用 100Ω 栅极串阻抑制振铃")
    basis = "MOSFET 导通损耗：P_cond = I² * Rds(on)；Vgs 裕量 = Vlogic - Vgs(th),max"
    c.add("mos.load_power", "P_load", p_load, "W", "FMOS_PLOAD",
          "P_load = Vcc * I_load", "负载功率定义", {"vcc": vcc, "iout": iout})
    c.add("mos.r_load", "R_load", r_load, "ohm", "FMOS_RLOAD",
          "R_load = Vcc / I_load", "欧姆定律", {"vcc": vcc, "iout": iout})
    c.add("mos.rds_on_max", "Rds(on),max", rds_max, "ohm", "FMOS_RDSMAX",
          "Rds(on) <= 5% * P_load / I_load²", "导通损耗预算（设计规则）",
          {"p_load": p_load, "iout": iout},
          [f"允许导通损耗 {r_loss_target*1000:.3f}mW，对应 Rds(on) <= {rds_max*1000:.3f}mΩ"])
    c.add("mos.r_gate", "R_g", r_gate, "ohm", "FMOS_RGATE",
          "R_g = 设计输入（默认 100Ω）", "栅极驱动设计规则", {"r_gate": r_gate})
    rds = c.design_num("mosfet.rds_on")
    if rds is not None:
        p_cond = iout * iout * rds
        c.add("mos.conduction_loss", "P_cond", p_cond, "W", "FMOS_PCOND",
              "P_cond = I_load² * Rds(on)", basis,
              {"iout": iout, "rds_on": rds},
              [f"Rds(on)={rds*1000:.3f}mΩ，导通损耗 {p_cond*1000:.3f}mW"])
        c.check("MOS.RDS_BUDGET", "导通损耗不得超过 5% 负载功率", p_cond <= r_loss_target,
                p_cond, r_loss_target, "W", "导通损耗预算", "HARD")
    else:
        c.unknown("mos.conduction_loss", "P_cond", "W",
                  "缺少真实 Rds(on) 数据，无法计算导通损耗；需 M4.3.2 器件选型。")
        c.check_unknown("MOS.RDS_BUDGET", "导通损耗是否在预算内（缺 Rds(on) 数据）",
                        "需要 M4.3.2 选型后的 Rds(on)")
    vgs_th = c.design_num("mosfet.vgs_th_max")
    if vgs_th is not None:
        margin = vlogic - vgs_th
        c.add("mos.vgs_margin", "ΔVgs", margin, "V", "FMOS_VGS",
              "ΔVgs = Vlogic - Vgs(th),max", basis,
              {"vlogic": vlogic, "vgs_th_max": vgs_th},
              [f"Vgs(th),max={vgs_th:g}V，裕量 {margin:g}V"])
        c.check("MOS.VGS_MARGIN", "栅极驱动必须高于 Vgs(th),max", margin > 0, margin, 0.0, "V",
                "MOSFET 阈值电压要求", "HARD")
        c.check("MOS.VGS_RECOMMENDED", "建议栅极裕量 >= 1V 以降低 Rds(on)", margin >= 1.0,
                margin, 1.0, "V", "MOSFET 驱动设计规则", "SOFT")
    else:
        c.unknown("mos.vgs_margin", "ΔVgs", "V",
                  "缺少真实 Vgs(th),max 数据，无法计算栅极裕量；需 M4.3.2 器件选型。")
        c.check_unknown("MOS.VGS_MARGIN", "栅极驱动是否高于 Vgs(th),max（缺器件数据）",
                        "需要 M4.3.2 选型后的 Vgs(th)")
    rth = c.design_num("mosfet.rth_ja")
    ta = c.design_num("mosfet.ta")
    if rth is not None and ta is not None and rds is not None:
        tj = ta + iout * iout * rds * rth
        c.add("mos.junction_temp", "T_j", tj, "°C", "FMOS_TJ",
              "T_j = Ta + I²*Rds(on)*RthJA", "热阻模型",
              {"ta": ta, "iout": iout, "rds_on": rds, "rth_ja": rth},
              [f"T_j={tj:.2f}°C"])
        c.check("MOS.TJ_LIMIT", "结温不得超过 125°C", tj <= 125.0, tj, 125.0, "°C",
                "器件 datasheet 最大结温", "HARD")
    else:
        c.unknown("mos.junction_temp", "T_j", "°C",
                  "缺少 Rds(on)/RthJA/Ta，无法计算结温；需 M4.3.2 真实器件数据。")
    if vlogic < 2.5:
        c.out.assumptions.append("控制电平低于 2.5V，必须选用逻辑电平（logic-level）MOSFET。")
    c.out.limitations.append("MOSFET 计算未包含开关损耗、栅极电荷与米勒平台，需要 M4.3.2/M4.3.3 核验。")


_CALCULATORS: dict[str, Callable[[Calc], None]] = {
    FAMILY_555: calc_555,
    FAMILY_MV: calc_multivibrator,
    FAMILY_LDO: calc_ldo,
    FAMILY_BUCK: calc_buck,
    FAMILY_NINV: calc_opamp_non_inverting,
    FAMILY_BUFFER: calc_opamp_buffer,
    FAMILY_RC: calc_lowpass,
    FAMILY_CMP: calc_comparator,
    FAMILY_MOS: calc_mosfet,
}

# 缺少这些器件相关结果时，报告状态保持 UNKNOWN，而不是 PASS。
CRITICAL_UNKNOWNS: dict[str, tuple[str, ...]] = {
    FAMILY_LDO: ("ldo.junction_temp",),
    FAMILY_MOS: ("mos.conduction_loss", "mos.vgs_margin"),
}


def calculator_for(family_id: str) -> Callable[[Calc], None] | None:
    return _CALCULATORS.get(family_id)


__all__ = [
    "Calc",
    "CalcOutput",
    "CRITICAL_UNKNOWNS",
    "FAMILY_555",
    "FAMILY_BUCK",
    "FAMILY_BUFFER",
    "FAMILY_CMP",
    "FAMILY_LDO",
    "FAMILY_MOS",
    "FAMILY_MV",
    "FAMILY_NINV",
    "FAMILY_RC",
    "calculator_for",
]
