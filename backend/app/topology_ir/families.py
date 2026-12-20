"""M4.2 拓扑族知识库（协议版本 m4.2-r2）。

每个拓扑族声明：
- 适用范围（必需参数、硬性适用性检查）；
- 结构（功能模块与模块连接，不含真实器件绑定）；
- 关键参数与派生规则；
- 验证规则（HARD/SOFT）；
- 不支持条件；
- 拓扑族版本。

本模块只做结构化规划，不选型、不计算器件取值、不执行 EDA。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Mapping

from .schema import (
    FamilyCategory,
    MissingParam,
    Module,
    NetMember,
    ParamValue,
    Port,
    ValidationRule,
    TopologyNet,
)

# ---------------------------------------------------------------- 参数名常量
SUPPLY_RAIL = "power.rails[0].voltage"
FREQUENCY = "performance.frequency"
DUTY = "performance.duty_cycle"
OUT_TYPE = "io.outputs[0].type"
OUT_LOAD = "io.outputs[0].load"
OUT_CURRENT = "performance.output_current"
INPUT_RANGE = "io.inputs[0].range"
INPUT_SIGNAL = "io.inputs[0].signal_type"
INPUT_IMPEDANCE = "io.inputs[0].source_impedance"
GAIN = "performance.gain"
BANDWIDTH = "performance.bandwidth"
CUTOFF = "performance.cutoff_frequency"
VIN = "power.input.voltage"
VIN_RANGE = "power.input.voltage_range"
VOUT = "power.output.voltage"
IOUT = "power.output.current"
THRESHOLD = "performance.threshold_voltage"
LOGIC_VOLTAGE = "control.logic_voltage"

DERIVED_PERIOD = "derived.timing.period_s"
DERIVED_LDO_DISSIPATION = "derived.power.dissipation_w"
DERIVED_LDO_EFFICIENCY = "derived.power.efficiency_est"
DERIVED_BUCK_DUTY = "derived.power.duty_cycle_ideal"
DERIVED_FEEDBACK_RATIO = "derived.analog.feedback_ratio"
DERIVED_DIVIDER_RATIO = "derived.analog.divider_ratio"
DERIVED_VGS_MARGIN = "derived.switch.vgs_margin"

LIMIT_NO_SELECTION = "M4.2 不进行器件选型；具体型号、阻容值与封装属于 M4.3/M4.4。"
LIMIT_NO_EDA = "M4.2 不执行真实 EDA 生成；NetlistPlan 转换只使用调用方提供的真实引脚绑定。"
LIMIT_DEVICE_CHECK = "器件额定值、容差与热设计核验属于 M4.3。"
LIMIT_PORT_BINDING = (
    "Topology 顶层端口（如 PWR/GND/OUT、VIN/VOUT）是外部接口声明，"
    "不是模块端点，未作为 connections 成员；M4.4 需通过连接器或端口符号绑定到真实网络。"
)
LIMIT_FIXED_OUTPUT_LDO = (
    "本结构假设固定输出版本的三端 LDO（无 ADJ/FB 引脚）；"
    "若选用可调 LDO，需要扩展反馈分压网络，属于 M4.3/M4.4。"
)
LIMIT_FIXED_OUTPUT_BUCK = (
    "本结构为基础异步 Buck 且假设固定输出版本（无 FB 分压与环路补偿）；"
    "可调输出或同步 Buck 需要扩展结构，属于 M4.3/M4.4。"
)


@dataclass
class TopologyDraft:
    ports: list[Port] = field(default_factory=list)
    modules: list[Module] = field(default_factory=list)
    connections: list[TopologyNet] = field(default_factory=list)
    conditions: dict[str, ParamValue] = field(default_factory=dict)
    parameters: dict[str, ParamValue] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FamilySpec:
    family_id: str
    version: str
    category: FamilyCategory
    label: str
    functions: tuple[str, ...]
    required: tuple[str, ...]
    required_groups: tuple[tuple[str, ...], ...]
    optional: tuple[str, ...]
    unsupported_conditions: tuple[str, ...]
    validation_rules: tuple[ValidationRule, ...]
    build: Callable[[Mapping[str, ParamValue]], TopologyDraft]
    check: Callable[[Mapping[str, ParamValue]], list[str]]


# ---------------------------------------------------------------- 取值辅助
def _present(params: Mapping[str, ParamValue], name: str) -> bool:
    item = params.get(name)
    return item is not None and item.status not in ("UNKNOWN", "NOT_APPLICABLE")


def _num(params: Mapping[str, ParamValue], name: str) -> float | None:
    item = params.get(name)
    if item is None or item.status in ("UNKNOWN", "NOT_APPLICABLE"):
        return None
    value = item.value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _text(params: Mapping[str, ParamValue], name: str) -> str | None:
    item = params.get(name)
    if item is None or item.status in ("UNKNOWN", "NOT_APPLICABLE"):
        return None
    return item.value if isinstance(item.value, str) else None


def _range(params: Mapping[str, ParamValue], name: str) -> tuple[float, float] | None:
    item = params.get(name)
    if item is None or item.status in ("UNKNOWN", "NOT_APPLICABLE"):
        return None
    value = item.value
    if isinstance(value, dict) and set(value) == {"min", "max"}:
        return float(value["min"]), float(value["max"])
    return None


def _copy(params: Mapping[str, ParamValue], names: tuple[str, ...]) -> dict[str, ParamValue]:
    return {name: params[name] for name in names if name in params}


def _derive(
    name: str,
    value: float,
    unit: str | None,
    rule_id: str,
    params: Mapping[str, ParamValue],
    inputs: tuple[str, ...],
    note: str = "",
) -> ParamValue:
    evidence: list[str] = []
    for item in inputs:
        for ev in params[item].evidence_ids if item in params else []:
            if ev not in evidence:
                evidence.append(ev)
    return ParamValue(
        name=name,
        value=value,
        unit=unit,
        status="DERIVED",
        source="DERIVED",
        rule_id=rule_id,
        evidence_ids=evidence,
        note=note,
    )


def _unknown(name: str, note: str) -> ParamValue:
    return ParamValue(
        name=name,
        value=None,
        status="UNKNOWN",
        source="RULE",
        note=note,
    )


def _port(port_id: str, direction: str, signal_type: str = "electrical") -> Port:
    return Port(port_id=port_id, direction=direction, signal_type=signal_type)  # type: ignore[arg-type]


def _two_terminal(module_id: str, role: str) -> Module:
    return Module(
        module_id=module_id,
        role=role,  # type: ignore[arg-type]
        ports=[_port("P1", "bidirectional"), _port("P2", "bidirectional")],
    )


def _net(net_id: str, net_class: str, members: list[tuple[str, str]], note: str = "") -> TopologyNet:
    return TopologyNet(
        net_id=net_id,
        net_class=net_class,  # type: ignore[arg-type]
        members=[NetMember(module_id=m, port_id=p) for m, p in members],
        note=note,
    )


def _vin_bounds(params: Mapping[str, ParamValue]) -> tuple[float | None, float | None]:
    bounds = _range(params, VIN_RANGE)
    if bounds is not None:
        return bounds
    nominal = _num(params, VIN)
    return (nominal, nominal)


def _check_positive(values: list[tuple[str, float | None]]) -> list[str]:
    issues: list[str] = []
    for name, value in values:
        if value is not None and value <= 0:
            issues.append(f"{name} 必须大于 0（实际 {value:g}）")
    return issues


def _check_numeric(params: Mapping[str, ParamValue], names: tuple[str, ...]) -> list[str]:
    """已提供但类型不是数值的参数必须判为不适用，不能静默当作缺失或有效。"""
    issues: list[str] = []
    for name in names:
        if not _present(params, name):
            continue
        value = params[name].value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            issues.append(f"{name} 必须是数值（实际 {value!r}）")
    return issues


def _check_range_param(params: Mapping[str, ParamValue], name: str) -> list[str]:
    if not _present(params, name):
        return []
    value = params[name].value
    if not (isinstance(value, dict) and set(value) == {"min", "max"}):
        return [f"{name} 必须是 {{min,max}} 范围（实际 {value!r}）"]
    return []


def _check_text(params: Mapping[str, ParamValue], name: str) -> list[str]:
    if not _present(params, name):
        return []
    if _text(params, name) is None:
        return [f"{name} 必须是字符串（实际 {params[name].value!r}）"]
    return []


# ---------------------------------------------------------------- 定时与振荡
def _build_555(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[
            _port("PWR_5V", "power"),
            _port("GND", "ground"),
            _port("OUT", "output"),
        ],
        modules=[
            Module(
                module_id="U1",
                role="timer_555",
                part_hint="NE555",
                ports=[
                    _port("VCC", "power"),
                    _port("GND", "ground"),
                    _port("TRIG", "input"),
                    _port("OUT", "output"),
                    _port("RESET", "input"),
                    _port("CONT", "input"),
                    _port("THRES", "input"),
                    _port("DISCH", "bidirectional"),
                ],
            ),
            _two_terminal("R1", "resistor"),
            _two_terminal("R2", "resistor"),
            _two_terminal("C1", "capacitor"),
            _two_terminal("C2", "capacitor"),
            _two_terminal("R3", "resistor"),
            Module(
                module_id="LED1",
                role="led",
                ports=[_port("A", "bidirectional"), _port("K", "bidirectional")],
            ),
        ],
        connections=[
            _net("5V", "power", [("U1", "VCC"), ("U1", "RESET"), ("R1", "P1")], "555 电源与 RESET"),
            _net("GND", "ground", [("U1", "GND"), ("C1", "P2"), ("C2", "P2"), ("LED1", "K")]),
            _net("N_DIS", "signal", [("R1", "P2"), ("R2", "P1"), ("U1", "DISCH")], "放电路径"),
            _net("N_TRIG", "signal", [("R2", "P2"), ("U1", "TRIG"), ("U1", "THRES"), ("C1", "P1")]),
            _net("N_CTRL", "signal", [("U1", "CONT"), ("C2", "P1")], "CONT 旁路"),
            _net("N_OUT", "signal", [("U1", "OUT"), ("R3", "P1")]),
            _net("N_LED", "signal", [("R3", "P2"), ("LED1", "A")]),
        ],
        conditions=_copy(params, (SUPPLY_RAIL, OUT_TYPE, OUT_LOAD, OUT_CURRENT)),
        parameters=_copy(params, (FREQUENCY, DUTY)),
        limitations=[LIMIT_NO_SELECTION, LIMIT_NO_EDA, LIMIT_DEVICE_CHECK],
    )
    freq = _num(params, FREQUENCY)
    if freq is not None and freq > 0:
        draft.parameters[DERIVED_PERIOD] = _derive(
            DERIVED_PERIOD, 1.0 / freq, "s", "RULE_TIMING_PERIOD", params, (FREQUENCY,)
        )
    return draft


def _check_555(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (SUPPLY_RAIL, FREQUENCY, DUTY)))
    issues.extend(_check_text(params, OUT_TYPE))
    supply = _num(params, SUPPLY_RAIL)
    if supply is not None and not (4.5 <= supply <= 15.0):
        issues.append(f"NE555 供电 {supply:g}V 超出数据手册 4.5–15V 范围")
    out_type = _text(params, OUT_TYPE)
    if out_type is not None and "LED" not in out_type.upper():
        issues.append(f"该复现案例要求 LED 输出，实际输出类型为 {out_type!r}")
    duty = _num(params, DUTY)
    if duty is not None and not (0.0 <= duty <= 100.0):
        issues.append(f"占空比 {duty:g}% 超出 0–100%")
    issues.extend(_check_positive([(FREQUENCY, _num(params, FREQUENCY))]))
    return issues


def _build_multivibrator(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[
            _port("PWR", "power"),
            _port("GND", "ground"),
            _port("OUT", "output"),
        ],
        modules=[
            Module(
                module_id="Q1",
                role="bjt_npn",
                ports=[_port("B", "input"), _port("C", "output"), _port("E", "bidirectional")],
            ),
            Module(
                module_id="Q2",
                role="bjt_npn",
                ports=[_port("B", "input"), _port("C", "output"), _port("E", "bidirectional")],
            ),
            _two_terminal("R1", "resistor"),
            _two_terminal("R2", "resistor"),
            _two_terminal("R3", "resistor"),
            _two_terminal("R4", "resistor"),
            _two_terminal("C1", "capacitor"),
            _two_terminal("C2", "capacitor"),
            Module(
                module_id="LED1",
                role="led",
                ports=[_port("A", "bidirectional"), _port("K", "bidirectional")],
            ),
        ],
        connections=[
            _net("5V", "power", [("R1", "P1"), ("R2", "P1"), ("R3", "P1"), ("R4", "P1")]),
            _net("GND", "ground", [("Q1", "E"), ("Q2", "E")]),
            _net("N_Q1C", "signal", [("R1", "P2"), ("Q1", "C"), ("C1", "P1")]),
            _net("N_Q2C", "signal", [("LED1", "K"), ("Q2", "C"), ("C2", "P1")]),
            _net("N_Q1B", "signal", [("R3", "P2"), ("Q1", "B"), ("C2", "P2")]),
            _net("N_Q2B", "signal", [("R4", "P2"), ("Q2", "B"), ("C1", "P2")]),
            _net("N_LED", "signal", [("R2", "P2"), ("LED1", "A")]),
        ],
        conditions=_copy(params, (SUPPLY_RAIL, OUT_TYPE, OUT_LOAD, OUT_CURRENT)),
        parameters=_copy(params, (FREQUENCY, DUTY)),
        limitations=[
            "分立多谐振荡器需要 M4.3 计算基极/集电极电阻与定时电容取值。",
            LIMIT_NO_EDA,
            LIMIT_DEVICE_CHECK,
        ],
    )
    freq = _num(params, FREQUENCY)
    if freq is not None and freq > 0:
        draft.parameters[DERIVED_PERIOD] = _derive(
            DERIVED_PERIOD, 1.0 / freq, "s", "RULE_TIMING_PERIOD", params, (FREQUENCY,)
        )
    return draft


def _check_multivibrator(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (SUPPLY_RAIL, FREQUENCY, DUTY)))
    issues.extend(_check_text(params, OUT_TYPE))
    supply = _num(params, SUPPLY_RAIL)
    if supply is not None and not (3.0 <= supply <= 15.0):
        issues.append(f"分立多谐振荡器供电 {supply:g}V 超出 3–15V 规划范围")
    out_type = _text(params, OUT_TYPE)
    if out_type is not None and "LED" not in out_type.upper():
        issues.append(f"该复现案例要求 LED 输出，实际输出类型为 {out_type!r}")
    issues.extend(_check_positive([(FREQUENCY, _num(params, FREQUENCY))]))
    return issues


# ---------------------------------------------------------------- 电源转换
def _build_ldo(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[_port("VIN", "power"), _port("VOUT", "power"), _port("GND", "ground")],
        modules=[
            Module(
                module_id="U1",
                role="regulator_ic",
                part_hint="three_terminal_fixed_output_ldo",
                ports=[_port("VIN", "power"), _port("VOUT", "power"), _port("GND", "ground")],
            ),
            _two_terminal("CIN1", "capacitor"),
            _two_terminal("COUT1", "capacitor"),
        ],
        connections=[
            _net("VIN", "power", [("U1", "VIN"), ("CIN1", "P1")]),
            _net("VOUT", "power", [("U1", "VOUT"), ("COUT1", "P1")]),
            _net("GND", "ground", [("U1", "GND"), ("CIN1", "P2"), ("COUT1", "P2")]),
        ],
        conditions=_copy(params, (VIN, VIN_RANGE, VOUT, IOUT)),
        limitations=[
            "LDO 压差、热阻与封装功耗需要 M4.3 结合真实器件 datasheet 核验。",
            LIMIT_FIXED_OUTPUT_LDO,
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )
    vin_min, vin_max = _vin_bounds(params)
    vout = _num(params, VOUT)
    iout = _num(params, IOUT)
    if vin_max is not None and vout is not None and iout is not None:
        draft.parameters[DERIVED_LDO_DISSIPATION] = _derive(
            DERIVED_LDO_DISSIPATION,
            (vin_max - vout) * iout,
            "W",
            "RULE_LDO_MAX_DISSIPATION",
            params,
            (VIN_RANGE if VIN_RANGE in params else VIN, VOUT, IOUT),
            note="按 Vin(max) 估算线性稳压最大功耗",
        )
        if vin_max > 0:
            draft.parameters[DERIVED_LDO_EFFICIENCY] = _derive(
                DERIVED_LDO_EFFICIENCY,
                vout / vin_max,
                "1",
                "RULE_LDO_EFFICIENCY_EST",
                params,
                (VIN_RANGE if VIN_RANGE in params else VIN, VOUT),
                note="线性稳压理想效率上界 Vout/Vin(max)",
            )
    return draft


def _check_ldo(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (VIN, VOUT, IOUT)))
    issues.extend(_check_range_param(params, VIN_RANGE))
    vin_min, _ = _vin_bounds(params)
    vout = _num(params, VOUT)
    iout = _num(params, IOUT)
    if vin_min is not None and vout is not None and vout >= vin_min:
        issues.append(f"LDO 需要 Vin(min) > Vout（Vin(min)={vin_min:g}V, Vout={vout:g}V）")
    issues.extend(_check_positive([(VOUT, vout), (IOUT, iout)]))
    return issues


def _build_buck(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[_port("VIN", "power"), _port("VOUT", "power"), _port("GND", "ground")],
        modules=[
            Module(
                module_id="U1",
                role="buck_regulator_ic",
                part_hint="fixed_output_async_buck_no_fb_divider",
                ports=[_port("VIN", "power"), _port("SW", "output"), _port("GND", "ground")],
            ),
            _two_terminal("L1", "inductor"),
            _two_terminal("CIN1", "capacitor"),
            _two_terminal("COUT1", "capacitor"),
            Module(
                module_id="D1",
                role="diode",
                ports=[_port("A", "bidirectional"), _port("K", "bidirectional")],
            ),
        ],
        connections=[
            _net("VIN", "power", [("U1", "VIN"), ("CIN1", "P1")]),
            _net("SW", "signal", [("U1", "SW"), ("L1", "P1"), ("D1", "K")], "开关节点"),
            _net("VOUT", "power", [("L1", "P2"), ("COUT1", "P1")]),
            _net("GND", "ground", [("U1", "GND"), ("CIN1", "P2"), ("COUT1", "P2"), ("D1", "A")]),
        ],
        conditions=_copy(params, (VIN, VIN_RANGE, VOUT, IOUT)),
        limitations=[
            "电感、输出电容与开关频率取值属于 M4.3；本拓扑只表达基础异步 Buck 结构。",
            LIMIT_FIXED_OUTPUT_BUCK,
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )
    vin_min, _ = _vin_bounds(params)
    vout = _num(params, VOUT)
    if vin_min is not None and vout is not None and vin_min > 0:
        draft.parameters[DERIVED_BUCK_DUTY] = _derive(
            DERIVED_BUCK_DUTY,
            vout / vin_min,
            "1",
            "RULE_BUCK_DUTY_IDEAL_AT_VIN_MIN",
            params,
            (VIN_RANGE if VIN_RANGE in params else VIN, VOUT),
            note="理想 Buck 占空比，按 Vin(min) 取最坏值",
        )
    return draft


def _check_buck(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (VIN, VOUT, IOUT)))
    issues.extend(_check_range_param(params, VIN_RANGE))
    vin_min, _ = _vin_bounds(params)
    vout = _num(params, VOUT)
    iout = _num(params, IOUT)
    if vin_min is not None and vout is not None:
        if vout >= vin_min:
            issues.append(f"基础 Buck 需要 Vin(min) > Vout（Vin(min)={vin_min:g}V, Vout={vout:g}V）")
        elif vin_min > 0 and vout / vin_min > 0.95:
            issues.append(
                f"Vin(min) 时理想占空比 {vout / vin_min:.3f} 超过 0.95，基础 Buck 不适用"
            )
    issues.extend(_check_positive([(VOUT, vout), (IOUT, iout)]))
    return issues


# ---------------------------------------------------------------- 信号放大
def _build_opamp_non_inverting(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[_port("VIN", "input"), _port("VOUT", "output"), _port("VCC", "power"), _port("GND", "ground")],
        modules=[
            Module(
                module_id="U1",
                role="opamp",
                ports=[
                    _port("VINP", "input"),
                    _port("VINN", "input"),
                    _port("VOUT", "output"),
                    _port("VCC", "power"),
                    _port("GND", "ground"),
                ],
            ),
            _two_terminal("RF1", "resistor"),
            _two_terminal("RG1", "resistor"),
            _two_terminal("C1", "capacitor"),
        ],
        connections=[
            _net("VIN", "signal", [("U1", "VINP")]),
            _net("FB", "signal", [("U1", "VINN"), ("RF1", "P2"), ("RG1", "P1")]),
            _net("VOUT", "signal", [("U1", "VOUT"), ("RF1", "P1")]),
            _net("VCC", "power", [("U1", "VCC"), ("C1", "P1")]),
            _net("GND", "ground", [("U1", "GND"), ("RG1", "P2"), ("C1", "P2")]),
        ],
        conditions=_copy(params, (SUPPLY_RAIL, INPUT_SIGNAL, INPUT_RANGE, OUT_LOAD)),
        parameters=_copy(params, (GAIN,)),
        limitations=[
            "输入共模、输出摆幅、GBW 与压摆率必须结合真实运放 datasheet 在 M4.3 核验。",
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )
    gain = _num(params, GAIN)
    if gain is not None and gain >= 1:
        draft.parameters[DERIVED_FEEDBACK_RATIO] = _derive(
            DERIVED_FEEDBACK_RATIO,
            gain - 1.0,
            "1",
            "RULE_NONINVERTING_FEEDBACK_RATIO",
            params,
            (GAIN,),
            note="G = 1 + Rf/Rg",
        )
    return draft


def _check_opamp_non_inverting(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (SUPPLY_RAIL, GAIN)))
    issues.extend(_check_range_param(params, INPUT_RANGE))
    gain = _num(params, GAIN)
    if gain is not None and gain < 1:
        issues.append(f"非反相放大需要 gain >= 1（实际 {gain:g}）；增益小于 1 属于衰减拓扑")
    supply = _num(params, SUPPLY_RAIL)
    bounds = _range(params, INPUT_RANGE)
    if supply is not None and bounds is not None:
        low, high = bounds
        if low < 0 or high > supply:
            issues.append(
                f"单电源运放输入范围 [{low:g},{high:g}]V 超出 0–{supply:g}V 电源轨"
            )
    return issues


def _build_opamp_buffer(params: Mapping[str, ParamValue]) -> TopologyDraft:
    return TopologyDraft(
        ports=[_port("VIN", "input"), _port("VOUT", "output"), _port("VCC", "power"), _port("GND", "ground")],
        modules=[
            Module(
                module_id="U1",
                role="opamp",
                ports=[
                    _port("VINP", "input"),
                    _port("VINN", "input"),
                    _port("VOUT", "output"),
                    _port("VCC", "power"),
                    _port("GND", "ground"),
                ],
            ),
            _two_terminal("C1", "capacitor"),
        ],
        connections=[
            _net("VIN", "signal", [("U1", "VINP")]),
            _net("VOUT", "signal", [("U1", "VOUT"), ("U1", "VINN")], "单位增益反馈"),
            _net("VCC", "power", [("U1", "VCC"), ("C1", "P1")]),
            _net("GND", "ground", [("U1", "GND"), ("C1", "P2")]),
        ],
        conditions=_copy(params, (SUPPLY_RAIL, INPUT_SIGNAL, INPUT_RANGE, OUT_LOAD)),
        parameters=_copy(params, (GAIN, BANDWIDTH)),
        limitations=[
            "输入共模、输出摆幅、GBW 与压摆率必须结合真实运放 datasheet 在 M4.3 核验。",
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )


def _check_opamp_buffer(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (SUPPLY_RAIL, GAIN)))
    issues.extend(_check_range_param(params, INPUT_RANGE))
    gain = _num(params, GAIN)
    if gain is not None and gain != 1.0:
        issues.append(f"电压跟随器要求 gain = 1（实际 {gain:g}）")
    supply = _num(params, SUPPLY_RAIL)
    bounds = _range(params, INPUT_RANGE)
    if supply is not None and bounds is not None:
        low, high = bounds
        if low < 0 or high > supply:
            issues.append(
                f"单电源运放输入范围 [{low:g},{high:g}]V 超出 0–{supply:g}V 电源轨"
            )
    return issues


def _build_lowpass(params: Mapping[str, ParamValue]) -> TopologyDraft:
    return TopologyDraft(
        ports=[_port("VIN", "input"), _port("VOUT", "output"), _port("GND", "ground")],
        modules=[_two_terminal("R1", "resistor"), _two_terminal("C1", "capacitor")],
        connections=[
            _net("VIN", "signal", [("R1", "P1")]),
            _net("VOUT", "signal", [("R1", "P2"), ("C1", "P1")]),
            _net("GND", "ground", [("C1", "P2")]),
        ],
        conditions=_copy(params, (INPUT_IMPEDANCE, OUT_LOAD)),
        parameters=_copy(params, (CUTOFF,)),
        limitations=[
            "R、C 具体取值与加载误差属于 M4.3；本拓扑只表达一阶无源 RC 低通结构。",
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )


def _check_lowpass(params: Mapping[str, ParamValue]) -> list[str]:
    issues = _check_numeric(params, (CUTOFF,))
    issues.extend(_check_positive([(CUTOFF, _num(params, CUTOFF))]))
    return issues


# ---------------------------------------------------------------- 比较与检测
def _build_comparator_threshold(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[_port("VIN", "input"), _port("VOUT", "output"), _port("VCC", "power"), _port("GND", "ground")],
        modules=[
            Module(
                module_id="U1",
                role="comparator",
                ports=[
                    _port("VINP", "input"),
                    _port("VINN", "input"),
                    _port("VOUT", "output"),
                    _port("VCC", "power"),
                    _port("GND", "ground"),
                ],
            ),
            _two_terminal("R1", "resistor"),
            _two_terminal("R2", "resistor"),
            _two_terminal("R3", "resistor"),
        ],
        connections=[
            _net("VIN", "signal", [("U1", "VINP")]),
            _net("VREF", "signal", [("U1", "VINN"), ("R1", "P2"), ("R2", "P1")], "阈值分压"),
            _net("VCC", "power", [("U1", "VCC"), ("R1", "P1"), ("R3", "P1")]),
            _net("GND", "ground", [("U1", "GND"), ("R2", "P2")]),
            _net("VOUT", "signal", [("U1", "VOUT"), ("R3", "P2")], "开集/开漏上拉"),
        ],
        conditions=_copy(params, (SUPPLY_RAIL, INPUT_SIGNAL, INPUT_RANGE)),
        parameters=_copy(params, (THRESHOLD,)),
        limitations=[
            "迟滞、输入失调与响应时间属于 M4.3；本拓扑只表达单阈值检测结构。",
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )
    supply = _num(params, SUPPLY_RAIL)
    threshold = _num(params, THRESHOLD)
    if supply is not None and supply > 0 and threshold is not None:
        draft.parameters[DERIVED_DIVIDER_RATIO] = _derive(
            DERIVED_DIVIDER_RATIO,
            threshold / supply,
            "1",
            "RULE_COMPARATOR_DIVIDER_RATIO",
            params,
            (SUPPLY_RAIL, THRESHOLD),
            note="阈值分压比 Vth/Vcc",
        )
    return draft


def _check_comparator(params: Mapping[str, ParamValue]) -> list[str]:
    issues: list[str] = []
    issues.extend(_check_numeric(params, (SUPPLY_RAIL, THRESHOLD)))
    issues.extend(_check_text(params, INPUT_SIGNAL))
    supply = _num(params, SUPPLY_RAIL)
    threshold = _num(params, THRESHOLD)
    if supply is not None and threshold is not None:
        if threshold <= 0:
            issues.append(f"阈值电压必须大于 0（实际 {threshold:g}V）")
        if threshold >= supply:
            issues.append(f"阈值电压 {threshold:g}V 必须低于电源轨 {supply:g}V")
    return issues


# ---------------------------------------------------------------- 开关控制
def _build_mosfet_low_side(params: Mapping[str, ParamValue]) -> TopologyDraft:
    draft = TopologyDraft(
        ports=[_port("VLOAD", "power"), _port("CTRL", "input"), _port("GND", "ground")],
        modules=[
            Module(
                module_id="Q1",
                role="mosfet_n",
                ports=[_port("G", "input"), _port("D", "output"), _port("S", "bidirectional")],
            ),
            _two_terminal("R1", "resistor"),
            _two_terminal("R2", "resistor"),
            _two_terminal("LOAD1", "load"),
        ],
        connections=[
            _net("VLOAD", "power", [("LOAD1", "P1")], "负载电源端（拓扑端口 VLOAD）"),
            _net("DRAIN", "signal", [("LOAD1", "P2"), ("Q1", "D")]),
            _net("GATE", "signal", [("Q1", "G"), ("R1", "P2")]),
            _net("CTRL", "signal", [("R1", "P1"), ("R2", "P1")]),
            _net("GND", "ground", [("Q1", "S"), ("R2", "P2")]),
        ],
        conditions=_copy(params, (SUPPLY_RAIL, OUT_TYPE, OUT_CURRENT, LOGIC_VOLTAGE)),
        parameters={DERIVED_VGS_MARGIN: _unknown(
            DERIVED_VGS_MARGIN,
            "Vgs(th) 与 Rds(on) 必须在 M4.3 由真实器件 datasheet 核验；当前保持 UNKNOWN。",
        )},
        limitations=[
            "栅极驱动裕量、导通损耗与热设计属于 M4.3；本拓扑只表达 N-MOS 低边开关结构。",
            LIMIT_NO_SELECTION,
            LIMIT_NO_EDA,
        ],
    )
    return draft


def _check_mosfet(params: Mapping[str, ParamValue]) -> list[str]:
    issues = _check_numeric(params, (SUPPLY_RAIL, OUT_CURRENT, LOGIC_VOLTAGE))
    issues.extend(_check_text(params, OUT_TYPE))
    issues.extend(
        _check_positive(
            [
                (OUT_CURRENT, _num(params, OUT_CURRENT)),
                (LOGIC_VOLTAGE, _num(params, LOGIC_VOLTAGE)),
            ]
        )
    )
    return issues


# ---------------------------------------------------------------- 拓扑族注册表
def _rule(rule_id: str, description: str, severity: str, applies_to: list[str]) -> ValidationRule:
    return ValidationRule(
        rule_id=rule_id,
        description=description,
        severity=severity,  # type: ignore[arg-type]
        applies_to=applies_to,
    )


FAMILIES: dict[str, FamilySpec] = {
    "analog.comparator_threshold": FamilySpec(
        family_id="analog.comparator_threshold",
        version="1.0.0",
        category="comparison_detection",
        label="单阈值电压比较器",
        functions=("threshold_detection",),
        required=(SUPPLY_RAIL, THRESHOLD, INPUT_SIGNAL),
        required_groups=(),
        optional=(INPUT_RANGE,),
        unsupported_conditions=(
            "阈值电压不在 0..Vcc 内（单电源比较器无法比较负压或超轨信号）",
            "需要迟滞/窗口比较时，本族只提供单阈值结构，需扩展拓扑",
        ),
        validation_rules=(
            _rule("VR-CMP-001", "0 < Vth < Vcc", "HARD", [THRESHOLD, SUPPLY_RAIL]),
            _rule("VR-CMP-002", "迟滞、失调与响应时间在 M4.3 结合器件核验", "SOFT", [THRESHOLD]),
        ),
        build=_build_comparator_threshold,
        check=_check_comparator,
    ),
    "analog.lowpass_rc": FamilySpec(
        family_id="analog.lowpass_rc",
        version="1.0.0",
        category="signal_filtering",
        label="一阶无源 RC 低通",
        functions=("low_pass_filter",),
        required=(CUTOFF, INPUT_IMPEDANCE, OUT_LOAD),
        required_groups=(),
        optional=("performance.order", "performance.tolerance"),
        unsupported_conditions=(
            "需要高阶或需要无源承载大电流时，本族不适用",
            "截止频率 <= 0 不成立",
        ),
        validation_rules=(
            _rule("VR-RC-001", "截止频率必须大于 0", "HARD", [CUTOFF]),
            _rule("VR-RC-002", "源阻抗与负载造成的加载误差在 M4.3 计算", "SOFT", [INPUT_IMPEDANCE, OUT_LOAD]),
        ),
        build=_build_lowpass,
        check=_check_lowpass,
    ),
    "analog.opamp_buffer": FamilySpec(
        family_id="analog.opamp_buffer",
        version="1.0.0",
        category="signal_amplification",
        label="运放电压跟随器",
        functions=("voltage_buffer",),
        required=(SUPPLY_RAIL, INPUT_RANGE, OUT_LOAD, BANDWIDTH),
        required_groups=(),
        optional=(INPUT_SIGNAL, "io.outputs[0].range", "performance.gain_tolerance"),
        unsupported_conditions=("gain 不等于 1（应改用非反相放大族）",),
        validation_rules=(
            _rule("VR-BUF-001", "单电源输入范围必须在 0..Vcc 内", "HARD", [INPUT_RANGE, SUPPLY_RAIL]),
            _rule("VR-BUF-002", "GBW/压摆率/失调在 M4.3 结合器件核验", "SOFT", [BANDWIDTH]),
        ),
        build=_build_opamp_buffer,
        check=_check_opamp_buffer,
    ),
    "analog.opamp_non_inverting": FamilySpec(
        family_id="analog.opamp_non_inverting",
        version="1.0.0",
        category="signal_amplification",
        label="运放非反相放大",
        functions=("amplification",),
        required=(SUPPLY_RAIL, GAIN, INPUT_RANGE, OUT_LOAD),
        required_groups=(),
        optional=(BANDWIDTH, INPUT_SIGNAL, "performance.gain_tolerance"),
        unsupported_conditions=(
            "gain < 1（衰减/反相拓扑不在本族）",
            "单电源输入范围超出 0..Vcc（需要双电源或轨到轨输入时另行确认）",
        ),
        validation_rules=(
            _rule("VR-NINV-001", "gain >= 1 且 G = 1 + Rf/Rg", "HARD", [GAIN]),
            _rule("VR-NINV-002", "单电源输入范围必须在 0..Vcc 内", "HARD", [INPUT_RANGE, SUPPLY_RAIL]),
            _rule("VR-NINV-003", "GBW、压摆率与失调在 M4.3 结合器件核验", "SOFT", [BANDWIDTH]),
        ),
        build=_build_opamp_non_inverting,
        check=_check_opamp_non_inverting,
    ),
    "power.buck_basic": FamilySpec(
        family_id="power.buck_basic",
        version="1.0.0",
        category="power_conversion",
        label="基础异步 Buck 降压",
        functions=("voltage_regulation",),
        required=(VIN_RANGE, VOUT, IOUT),
        required_groups=(),
        optional=(VIN, "power.efficiency_priority", "power.noise_priority"),
        unsupported_conditions=(
            "Vin(min) <= Vout（基础 Buck 不能升压）",
            "Vin(min) 时理想占空比 > 0.95（超出基础 Buck 合理范围）",
        ),
        validation_rules=(
            _rule("VR-BUCK-001", "Vin(min) > Vout", "HARD", [VIN_RANGE, VOUT]),
            _rule("VR-BUCK-002", "D = Vout/Vin(min) <= 0.95", "HARD", [DERIVED_BUCK_DUTY]),
            _rule("VR-BUCK-003", "电感/电容/开关频率选址属于 M4.3", "SOFT", [DERIVED_BUCK_DUTY]),
        ),
        build=_build_buck,
        check=_check_buck,
    ),
    "power.ldo_linear": FamilySpec(
        family_id="power.ldo_linear",
        version="1.0.0",
        category="power_conversion",
        label="线性稳压 LDO",
        functions=("voltage_regulation",),
        required=(VIN_RANGE, VOUT, IOUT),
        required_groups=(),
        optional=(VIN, "power.efficiency_priority", "power.noise_priority"),
        unsupported_conditions=(
            "Vin(min) <= Vout（线性稳压不能升压）",
            "Vout 或 Iout <= 0",
        ),
        validation_rules=(
            _rule("VR-LDO-001", "Vin(min) > Vout", "HARD", [VIN_RANGE, VOUT]),
            _rule("VR-LDO-002", "压差与热阻在 M4.3 结合真实器件核验", "SOFT", [DERIVED_LDO_DISSIPATION]),
            _rule("VR-LDO-003", "最大功耗按 Vin(max) 估算", "SOFT", [DERIVED_LDO_DISSIPATION]),
        ),
        build=_build_ldo,
        check=_check_ldo,
    ),
    "switch.mosfet_low_side": FamilySpec(
        family_id="switch.mosfet_low_side",
        version="1.0.0",
        category="switch_control",
        label="N-MOSFET 低边开关",
        functions=("low_side_switch",),
        required=(SUPPLY_RAIL, OUT_CURRENT, LOGIC_VOLTAGE, OUT_TYPE),
        required_groups=(),
        optional=(),
        unsupported_conditions=(
            "需要高边开关或双向开关时，本族不适用",
            "负载电流或控制电平 <= 0",
        ),
        validation_rules=(
            _rule("VR-MOS-001", "负载电流与控制电平必须大于 0", "HARD", [OUT_CURRENT, LOGIC_VOLTAGE]),
            _rule("VR-MOS-002", "Vgs(th)/Rds(on)/热设计在 M4.3 由真实器件核验", "SOFT", [DERIVED_VGS_MARGIN]),
        ),
        build=_build_mosfet_low_side,
        check=_check_mosfet,
    ),
    "timing.astable_555": FamilySpec(
        family_id="timing.astable_555",
        version="1.0.0",
        category="timing_oscillation",
        label="555 无稳态多谐振荡器",
        functions=("oscillate_astable",),
        required=(SUPPLY_RAIL, FREQUENCY, OUT_TYPE),
        required_groups=((OUT_LOAD, OUT_CURRENT),),
        optional=(DUTY, "performance.frequency_tolerance"),
        unsupported_conditions=(
            "供电超出 NE555 数据手册 4.5–15V 范围",
            "输出类型不是 LED（本复现案例约束）",
        ),
        validation_rules=(
            _rule("VR-555-001", "4.5V <= Vcc <= 15V", "HARD", [SUPPLY_RAIL]),
            _rule("VR-555-002", "TRIG 与 THRES 必须短接，定时电容接 TRIG/THRES", "HARD", ["N_TRIG"]),
            _rule("VR-555-003", "R1/R2/C1 与 LED 限流电阻取值属于 M4.3", "SOFT", [FREQUENCY]),
        ),
        build=_build_555,
        check=_check_555,
    ),
    "timing.astable_multivibrator": FamilySpec(
        family_id="timing.astable_multivibrator",
        version="1.0.0",
        category="timing_oscillation",
        label="分立三极管无稳态多谐振荡器",
        functions=("oscillate_astable", "blink_unspecified"),
        required=(SUPPLY_RAIL, FREQUENCY, OUT_TYPE),
        required_groups=((OUT_LOAD, OUT_CURRENT),),
        optional=(DUTY, "performance.frequency_tolerance"),
        unsupported_conditions=(
            "供电超出 3–15V 规划范围",
            "输出类型不是 LED（本复现案例约束）",
        ),
        validation_rules=(
            _rule("VR-MV-001", "3V <= Vcc <= 15V", "HARD", [SUPPLY_RAIL]),
            _rule("VR-MV-002", "两个集电极与两个基极回路都必须闭合", "HARD", ["N_Q1C", "N_Q2C"]),
            _rule("VR-MV-003", "基极/集电极电阻与定时电容取值属于 M4.3", "SOFT", [FREQUENCY]),
        ),
        build=_build_multivibrator,
        check=_check_multivibrator,
    ),
}

# 功能 → 候选族映射：只枚举候选，不替用户选择，也不代表推荐顺序。
FUNCTION_FAMILIES: dict[str, tuple[str, ...]] = {
    "oscillate_astable": ("timing.astable_555", "timing.astable_multivibrator"),
    "blink_unspecified": ("timing.astable_555", "timing.astable_multivibrator"),
    "voltage_regulation": ("power.buck_basic", "power.ldo_linear"),
    "voltage_buffer": ("analog.opamp_buffer",),
    "amplification": ("analog.opamp_non_inverting",),
    "low_pass_filter": ("analog.lowpass_rc",),
    "threshold_detection": ("analog.comparator_threshold",),
    "low_side_switch": ("switch.mosfet_low_side",),
}

# Requirement IR 的候选族提示 → M4.2 功能（用于 M4.1 标记 UNSUPPORTED 的情形）。
CANDIDATE_FAMILY_FUNCTIONS: dict[str, str] = {
    "analog.comparator": "threshold_detection",
    "power.buck_switching": "voltage_regulation",
}

FAMILY_IDS: tuple[str, ...] = tuple(sorted(FAMILIES))
CATEGORIES: tuple[str, ...] = (
    "timing_oscillation",
    "power_conversion",
    "signal_amplification",
    "signal_filtering",
    "comparison_detection",
    "switch_control",
)


def get_family(family_id: str) -> FamilySpec | None:
    return FAMILIES.get(family_id)


def families_for_function(function: str) -> tuple[str, ...]:
    return FUNCTION_FAMILIES.get(function, ())


def evaluate_required(family_id: str, params: Mapping[str, ParamValue]) -> list[MissingParam]:
    spec = FAMILIES[family_id]
    missing: list[MissingParam] = []
    for name in spec.required:
        if not _present(params, name):
            missing.append(MissingParam(name=name, required_by="parameter"))
    for group in spec.required_groups:
        if not any(_present(params, name) for name in group):
            missing.append(MissingParam(name="one_of:" + "|".join(group), required_by="parameter"))
    return missing


__all__ = [
    "CATEGORIES",
    "CANDIDATE_FAMILY_FUNCTIONS",
    "FAMILIES",
    "FAMILY_IDS",
    "FUNCTION_FAMILIES",
    "FamilySpec",
    "TopologyDraft",
    "evaluate_required",
    "families_for_function",
    "get_family",
]
