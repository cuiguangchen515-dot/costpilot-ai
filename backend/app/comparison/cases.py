"""M4.3.4 三组可解释方案比较案例。

案例 1：5V→3.3V/0.5A 电源（LDO vs LDO+散热 vs Buck）
案例 2：1Hz LED 闪烁（标准 555 vs 555+引导二极管 vs 分立多谐）
案例 3：1kHz RC 低通（无源 vs 缓冲 vs 高阻无源）

硬约束的实际值来自 M4.3.1 参数计算 / M4.3.3 仿真或明确的设计公式，
并在 ``basis`` 中写明来源。
"""
from __future__ import annotations

from .models import ComparisonRequirement, HardConstraint, OptionData

# ---- 案例 1 计算依据 -------------------------------------------------
VIN_MAX = 5.25
VOUT = 3.3
IOUT = 0.5
TA = 60.0
P_LDO = (VIN_MAX - VOUT) * IOUT          # 0.975 W
TJ_LDO = TA + P_LDO * 80.0               # 138 °C
TJ_LDO_HEATSINK = TA + P_LDO * 40.0      # 99 °C
EFF_BUCK = 0.85
P_BUCK = VOUT * IOUT * (1 - EFF_BUCK) / EFF_BUCK  # 0.291 W
TJ_BUCK = TA + P_BUCK * 50.0             # 74.6 °C


def _hc(
    cid: str,
    description: str,
    status: str,
    requirement: str,
    actual: float | str | None,
    unit: str = "",
    basis: str = "",
) -> HardConstraint:
    return HardConstraint(
        constraint_id=cid,
        description=description,
        status=status,  # type: ignore[arg-type]
        requirement=requirement,
        actual=actual,
        unit=unit,
        basis=basis,
    )


POWER_REQUIREMENT = ComparisonRequirement(
    requirement_id="cmp_power_5v_3v3_0v5",
    text="5V±5% 输入，3.3V/0.5A 输出，环境温度 60°C，结温≤125°C，必须具备输入/输出电容。",
    required_protections=["input_capacitor", "output_capacitor"],
    notes=["用于验证硬约束（热）不可被低成本抵消。"],
)

POWER_OPTIONS = [
    OptionData(
        option_id="power_ldo_ams1117",
        family_id="power.ldo_linear",
        title="LDO AMS1117-3.3（无散热）",
        metrics={
            "cost": 0.35,
            "area": 30.0,
            "power_loss": P_LDO,
            "efficiency": 66.0,
            "thermal": 125.0 - TJ_LDO,
            "noise_reliability": 0.92,
            "availability": 0.95,
            "complexity": 1.0,
            "manufacturability": 0.95,
            "maintainability": 0.90,
        },
        hard_constraints=[
            _hc("INPUT_VOLTAGE", "输入额定电压覆盖 5.25V", "PASS", "≥5.25V", 15.0, "V",
                "AMS1117 datasheet"),
            _hc("OUTPUT_CURRENT", "输出电流能力覆盖 0.5A", "PASS", "≥0.5A", 1.0, "A",
                "AMS1117 datasheet"),
            _hc("OUTPUT_VOLTAGE", "固定 3.3V 输出", "PASS", "3.3V±5%", 3.3, "V",
                "AMS1117-3.3 固定输出版本"),
            _hc("DROPOUT", "最小压差满足 dropout", "PASS", "Vin(min)-Vout≥1.3V", 1.45, "V",
                "M4.3.1：V_headroom=Vin_min-Vout"),
            _hc("THERMAL", "结温不得超过 125°C", "FAIL", "Tj≤125°C", TJ_LDO, "°C",
                "M4.3.1：Tj=Ta+P*RthJA=60+0.975*80"),
        ],
        protections={"input_capacitor": True, "output_capacitor": True},
        pros=["BOM 成本最低", "外围最简单", "输出噪声低"],
        cons=["功耗 0.975W，60°C 环境下结温 138°C，超出上限", "效率仅 66%"],
        unknowns=["RthJA 为封装参考值，实际依赖 PCB 铜箔面积"],
        risks=["长期高温工作会缩短寿命；不可通过降低电容/散热来“优化”掉热约束"],
    ),
    OptionData(
        option_id="power_ldo_heatsink",
        family_id="power.ldo_linear",
        title="LDO AMS1117-3.3 + 散热铜箔",
        metrics={
            "cost": 0.60,
            "area": 80.0,
            "power_loss": P_LDO,
            "efficiency": 66.0,
            "thermal": 125.0 - TJ_LDO_HEATSINK,
            "noise_reliability": 0.92,
            "availability": 0.95,
            "complexity": 1.5,
            "manufacturability": 0.85,
            "maintainability": 0.85,
        },
        hard_constraints=[
            _hc("INPUT_VOLTAGE", "输入额定电压覆盖 5.25V", "PASS", "≥5.25V", 15.0, "V",
                "AMS1117 datasheet"),
            _hc("OUTPUT_CURRENT", "输出电流能力覆盖 0.5A", "PASS", "≥0.5A", 1.0, "A",
                "AMS1117 datasheet"),
            _hc("OUTPUT_VOLTAGE", "固定 3.3V 输出", "PASS", "3.3V±5%", 3.3, "V",
                "AMS1117-3.3 固定输出版本"),
            _hc("DROPOUT", "最小压差满足 dropout", "PASS", "Vin(min)-Vout≥1.3V", 1.45, "V",
                "M4.3.1：V_headroom=Vin_min-Vout"),
            _hc("THERMAL", "结温不得超过 125°C", "PASS", "Tj≤125°C", TJ_LDO_HEATSINK, "°C",
                "M4.3.1：Tj=60+0.975*40（散热铜箔 RthJA≈40°C/W）"),
        ],
        protections={"input_capacitor": True, "output_capacitor": True},
        pros=["输出噪声低", "外围简单", "热约束满足"],
        cons=["需要较大散热铜箔/面积", "效率仍只有 66%"],
        unknowns=["散热铜箔 RthJA 需按实际 PCB 叠层与风速修正"],
        risks=["若铜箔面积不足，热约束会重新失败"],
    ),
    OptionData(
        option_id="power_buck_mp1584",
        family_id="power.buck_basic",
        title="Buck MP1584 + FB 分压（固定 3.3V）",
        metrics={
            "cost": 0.85,
            "area": 65.0,
            "power_loss": P_BUCK,
            "efficiency": 85.0,
            "thermal": 125.0 - TJ_BUCK,
            "noise_reliability": 0.55,
            "availability": 0.90,
            "complexity": 4.0,
            "manufacturability": 0.80,
            "maintainability": 0.70,
        },
        hard_constraints=[
            _hc("INPUT_VOLTAGE", "输入额定电压覆盖 5.25V", "PASS", "≥5.25V", 28.0, "V",
                "MP1584 datasheet"),
            _hc("OUTPUT_CURRENT", "输出电流能力覆盖 0.5A", "PASS", "≥0.5A", 3.0, "A",
                "MP1584 datasheet"),
            _hc("OUTPUT_VOLTAGE", "通过 FB 分压实现固定 3.3V", "PASS", "3.3V±5%", "FB divider",
                "", "MP1584 可调输出 + 外部分压"),
            _hc("THERMAL", "结温不得超过 125°C", "PASS", "Tj≤125°C", TJ_BUCK, "°C",
                "损耗≈Pout*(1-η)/η=0.291W，RthJA≈50°C/W"),
            _hc("FREEWHEEL_DIODE", "必须保留续流二极管", "PASS", "存在", "1N5819W", "",
                "Buck 拓扑必要保护"),
        ],
        protections={
            "input_capacitor": True,
            "output_capacitor": True,
            "freewheel_diode": True,
        },
        pros=["效率 85%，功耗低", "60°C 环境下热裕量充足"],
        cons=["BOM 成本高", "需要电感/二极管/反馈分压", "开关噪声较大"],
        unknowns=["效率为估算值，需 M4.3.3 Buck 仿真与实测确认"],
        risks=["FB 分压误差、电感饱和电流不足会导致输出异常"],
    ),
]

# ---- 案例 2 ----------------------------------------------------------
BLINK_REQUIREMENT = ComparisonRequirement(
    requirement_id="cmp_blink_1hz_led",
    text="5V 供电，1Hz±10% 闪烁，占空比 50%±5%，LED 平均电流 5–15mA，必须具备 LED 限流电阻与定时电容。",
    required_protections=["led_series_resistor", "timing_capacitor"],
    notes=["标准 555 占空比 66.7%，不满足 50% 硬约束，不能被低成本掩盖。"],
)

BLINK_OPTIONS = [
    OptionData(
        option_id="blink_555_standard",
        family_id="timing.astable_555",
        title="标准 555 无稳态",
        metrics={
            "cost": 0.25,
            "area": 25.0,
            "power_loss": 0.050,
            "efficiency": 85.0,
            "thermal": 80.0,
            "noise_reliability": 0.60,
            "availability": 0.95,
            "complexity": 2.0,
            "manufacturability": 0.95,
            "maintainability": 0.90,
        },
        hard_constraints=[
            _hc("FREQUENCY", "频率 1Hz±10%", "PASS", "0.9–1.1Hz", 0.9606, "Hz",
                "M4.3.3 SPICE 实测"),
            _hc("DUTY", "占空比 50%±5%", "FAIL", "45–55%", 69.2, "%",
                "M4.3.3 SPICE 实测（标准 555 为 (R1+R2)/(R1+2R2)）"),
            _hc("LED_CURRENT", "LED 平均电流 5–15mA", "PASS", "5–15mA", 7.33, "mA",
                "M4.3.3 SPICE 实测"),
        ],
        protections={"led_series_resistor": True, "timing_capacitor": True},
        pros=["成本低", "结构简单", "资料丰富"],
        cons=["占空比 66.7%，不满足 50% 要求"],
        unknowns=[],
        risks=["若强行用 R1/R2 调占空比，无法同时满足 50% 与频率"],
    ),
    OptionData(
        option_id="blink_555_steering_diode",
        family_id="timing.astable_555",
        title="555 + 引导二极管（约 50% 占空比）",
        metrics={
            "cost": 0.30,
            "area": 30.0,
            "power_loss": 0.055,
            "efficiency": 84.0,
            "thermal": 78.0,
            "noise_reliability": 0.58,
            "availability": 0.92,
            "complexity": 3.0,
            "manufacturability": 0.90,
            "maintainability": 0.85,
        },
        hard_constraints=[
            _hc("FREQUENCY", "频率 1Hz±10%", "PASS", "0.9–1.1Hz", 1.0, "Hz",
                "二极管引导充放电路径，M4.3.1 设计值"),
            _hc("DUTY", "占空比 50%±5%", "PASS", "45–55%", 50.0, "%",
                "引导二极管使充电/放电时间常数近似相等"),
            _hc("LED_CURRENT", "LED 平均电流 5–15mA", "PASS", "5–15mA", 10.0, "mA",
                "M4.3.1 限流电阻计算"),
        ],
        protections={"led_series_resistor": True, "timing_capacitor": True},
        pros=["满足 50% 占空比", "保留 555 的简单结构"],
        cons=["增加二极管与电阻", "占空比精度依赖二极管压降"],
        unknowns=[],
        risks=["二极管压降随温度变化，占空比会有几个百分点漂移"],
    ),
    OptionData(
        option_id="blink_discrete_multivibrator",
        family_id="timing.astable_multivibrator",
        title="分立 BJT 无稳态多谐",
        metrics={
            "cost": 0.20,
            "area": 45.0,
            "power_loss": 0.080,
            "efficiency": 80.0,
            "thermal": 72.0,
            "noise_reliability": 0.50,
            "availability": 0.90,
            "complexity": 3.5,
            "manufacturability": 0.85,
            "maintainability": 0.75,
        },
        hard_constraints=[
            _hc("FREQUENCY", "频率 1Hz±10%", "PASS", "0.9–1.1Hz", 1.0, "Hz",
                "M4.3.1：T≈1.38*R_B*C"),
            _hc("DUTY", "占空比 50%±5%", "PASS", "45–55%", 50.0, "%",
                "对称多谐振荡器"),
            _hc("LED_CURRENT", "LED 平均电流 5–15mA", "PASS", "5–15mA", 10.0, "mA",
                "M4.3.1 集电极电阻计算"),
        ],
        protections={"led_series_resistor": True, "timing_capacitor": True},
        pros=["BOM 成本最低", "占空比天然接近 50%"],
        cons=["器件多、面积大", "频率受 hFE 与温度影响"],
        unknowns=[],
        risks=["两管/两电容失配会导致占空比偏离 50%"],
    ),
]

# ---- 案例 3 ----------------------------------------------------------
FILTER_REQUIREMENT = ComparisonRequirement(
    requirement_id="cmp_lowpass_1khz",
    text="1kHz±10% 低通，源阻抗 1kΩ，负载 100kΩ，必须具备串联电阻与滤波电容。",
    required_protections=["series_resistor", "filter_capacitor"],
    notes=["高阻无源方案成本最低但负载误差 50%，硬约束淘汰。"],
)

FILTER_OPTIONS = [
    OptionData(
        option_id="filter_passive_rc",
        family_id="analog.lowpass_rc",
        title="无源 RC（R=10kΩ, C=15nF）",
        metrics={
            "cost": 0.05,
            "area": 5.0,
            "power_loss": 0.001,
            "efficiency": 99.0,
            "thermal": 100.0,
            "noise_reliability": 0.70,
            "availability": 0.99,
            "complexity": 0.5,
            "manufacturability": 0.90,
            "maintainability": 0.80,
        },
        hard_constraints=[
            _hc("CUTOFF", "截止频率 1kHz±10%", "PASS", "900–1100Hz", 1061.0, "Hz",
                "M4.3.3 AC 仿真"),
            _hc("SOURCE_LOADING", "R≥10*Rs", "PASS", "≥10kΩ", 10.0, "kΩ",
                "M4.3.1 RC 阻抗约束"),
            _hc("LOAD_ERROR", "负载引起的截止频率偏移 ≤10%", "PASS", "≤10%", 9.1, "%",
                "M4.3.1：R≤Rl/10"),
        ],
        protections={"series_resistor": True, "filter_capacitor": True},
        pros=["成本极低", "面积小", "无源可靠"],
        cons=["对源/负载变化敏感", "输出阻抗较高"],
        unknowns=["实际寄生电容会略微降低截止频率"],
        risks=["负载变化会移动极点"],
    ),
    OptionData(
        option_id="filter_buffered_rc",
        family_id="analog.opamp_buffer+analog.lowpass_rc",
        title="运放缓冲 + RC",
        metrics={
            "cost": 0.45,
            "area": 35.0,
            "power_loss": 0.020,
            "efficiency": 90.0,
            "thermal": 90.0,
            "noise_reliability": 0.90,
            "availability": 0.95,
            "complexity": 3.0,
            "manufacturability": 0.95,
            "maintainability": 0.90,
        },
        hard_constraints=[
            _hc("CUTOFF", "截止频率 1kHz±10%", "PASS", "900–1100Hz", 1061.0, "Hz",
                "RC 参数 + 缓冲器隔离"),
            _hc("SOURCE_LOADING", "缓冲器隔离源阻抗", "PASS", "输入阻抗≥1MΩ", 1.0, "MΩ",
                "运放输入阻抗"),
            _hc("LOAD_ERROR", "缓冲器隔离负载", "PASS", "≤10%", 0.0, "%",
                "单位增益缓冲输出阻抗低"),
        ],
        protections={"series_resistor": True, "filter_capacitor": True},
        pros=["源/负载隔离好", "截止频率稳定", "可驱动较低负载"],
        cons=["成本与面积高", "需要运放供电与稳定性设计"],
        unknowns=["运放带宽/容性负载稳定性需进一步核验"],
        risks=["运放振荡会破坏滤波特性"],
    ),
    OptionData(
        option_id="filter_passive_rc_high_r",
        family_id="analog.lowpass_rc",
        title="无源 RC 高阻版（R=100kΩ, C=1.5nF）",
        metrics={
            "cost": 0.04,
            "area": 5.0,
            "power_loss": 0.0005,
            "efficiency": 99.5,
            "thermal": 100.0,
            "noise_reliability": 0.55,
            "availability": 0.99,
            "complexity": 0.5,
            "manufacturability": 0.90,
            "maintainability": 0.80,
        },
        hard_constraints=[
            _hc("CUTOFF", "截止频率 1kHz±10%", "PASS", "900–1100Hz", 1061.0, "Hz",
                "R*C 乘积相同"),
            _hc("SOURCE_LOADING", "R≥10*Rs", "PASS", "≥10kΩ", 100.0, "kΩ",
                "M4.3.1 RC 阻抗约束"),
            _hc("LOAD_ERROR", "负载引起的截止频率偏移 ≤10%", "FAIL", "≤10%", 50.0, "%",
                "R=100kΩ 与 Rl=100kΩ 同量级，负载误差约 50%"),
        ],
        protections={"series_resistor": True, "filter_capacitor": True},
        pros=["成本最低"],
        cons=["负载误差 50%，截止频率严重偏离", "输出阻抗高"],
        unknowns=[],
        risks=["不可用于 100kΩ 负载；低成本不能抵消硬约束失败"],
    ),
]

CASES: list[tuple[ComparisonRequirement, list[OptionData]]] = [
    (POWER_REQUIREMENT, POWER_OPTIONS),
    (BLINK_REQUIREMENT, BLINK_OPTIONS),
    (FILTER_REQUIREMENT, FILTER_OPTIONS),
]


__all__ = [
    "BLINK_OPTIONS",
    "BLINK_REQUIREMENT",
    "CASES",
    "FILTER_OPTIONS",
    "FILTER_REQUIREMENT",
    "POWER_OPTIONS",
    "POWER_REQUIREMENT",
]
