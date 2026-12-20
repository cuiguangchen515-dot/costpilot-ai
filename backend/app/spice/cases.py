"""M4.3.3 四个可复现 SPICE 案例的网表生成。

模型均为行为级/理想化模型，来源与版本在 ``ModelRef`` 中声明；
仿真只证明该模型与条件下成立，不等同于实物验证。
"""
from __future__ import annotations

from .models import ModelRef, SimulationCase

BEHAVIORAL_MODEL = ModelRef(
    name="COSTPILOT_BEHAVIORAL",
    kind="behavioral",
    source_ref="CostPilot M4.3.3 行为级模型（非厂商 SPICE 模型）",
    data_version="m4.3.3-r1",
    trust="BEHAVIORAL",
    note="用于验证拓扑与参数趋势，不代表器件厂商模型精度。",
)

NE555_MODEL = ModelRef(
    name="NE555_MACROMODEL",
    kind="behavioral",
    source_ref="CostPilot NE555 行为级宏模型：1/3、2/3 Vcc 比较 + SR 锁存 + 放电开关",
    data_version="m4.3.3-r1",
    trust="BEHAVIORAL",
)

LED_MODEL = ModelRef(
    name="LED_RED_MODEL",
    kind="diode",
    source_ref="红色 LED 简化二极管模型 Is=1e-16 N=2.5 Rs=5",
    data_version="m4.3.3-r1",
    trust="BEHAVIORAL",
)

OPAMP_MODEL = ModelRef(
    name="OPAMP_1MHZ_GBW",
    kind="behavioral",
    source_ref="理想运放 + 10Hz 主极点，开环增益 1e5，GBW≈1MHz",
    data_version="m4.3.3-r1",
    trust="BEHAVIORAL",
)

BUCK_MODEL = ModelRef(
    name="BUCK_IDEAL_SWITCH",
    kind="behavioral",
    source_ref="理想开关 + 肖特基二极管 + 功率电感/电容",
    data_version="m4.3.3-r1",
    trust="BEHAVIORAL",
)


def build_555_case(
    *,
    vcc: float = 5.0,
    r1: float = 68000.0,
    r2: float = 68000.0,
    c1: float = 6.8e-06,
    r3: float = 270.0,
    stop_time: float = 6.0,
    step_time: float = 2e-04,
) -> SimulationCase:
    netlist = f"""* M4.3.3 555 astable LED blink (behavioral macromodel)
VCC vcc 0 DC {vcc:g}
R1 vcc dis {r1:g}
R2 dis tim {r2:g}
C1 tim 0 {c1:g} ic=0
* 555 macromodel: Schmitt trigger on timing node -> discharge switch
Sdis dis 0 tim 0 SWDIS
.model SWDIS SW(Ron=10 Roff=1Meg Vt=2.5 Vh=0.8333)
Bout out 0 V = 0.1 + (V(vcc)-0.1) * (V(dis) > 1.0)
R3 out led_a {r3:g}
DLED led_a led_k DLED
.model DLED D(Is=1e-16 N=2.5 Rs=5)
Vsen led_k 0 0
.options reltol=1e-3 abstol=1e-9 vntol=1e-4
.control
set wr_singlescale
set wr_vecnames
tran {step_time:g} {stop_time:g}
wrdata 555.csv v(out) v(tim) i(Vsen) v(dis)
.endc
.end
"""
    return SimulationCase(
        case_id="spice_555_led",
        title="555 LED 闪烁：频率、占空比、LED 电流",
        analysis="tran",
        netlist=netlist,
        models=[NE555_MODEL, LED_MODEL],
        run_parameters={
            "vcc_v": vcc,
            "r1_ohm": r1,
            "r2_ohm": r2,
            "c1_f": c1,
            "r3_ohm": r3,
            "stop_time_s": stop_time,
            "step_time_s": step_time,
        },
        notes=[
            "NE555 为行为级宏模型（比较器 + 锁存 + 放电开关），不是厂商晶体管级模型。",
            "LED 采用简化二极管模型，用于验证电流量级与开关行为。",
        ],
    )


def build_rc_case(
    *,
    r: float = 10000.0,
    c: float = 15e-09,
    f_start: float = 10.0,
    f_stop: float = 100000.0,
    points_per_decade: int = 200,
) -> SimulationCase:
    netlist = f"""* M4.3.3 RC low-pass AC analysis
VIN in 0 DC 0 AC 1
R1 in out {r:g}
C1 out 0 {c:g}
.control
set wr_singlescale
set wr_vecnames
ac dec {points_per_decade} {f_start:g} {f_stop:g}
wrdata rc.csv vdb(out) vp(out)
.endc
.end
"""
    return SimulationCase(
        case_id="spice_rc_lowpass",
        title="RC 低通：截止频率与频率响应",
        analysis="ac",
        netlist=netlist,
        models=[BEHAVIORAL_MODEL],
        run_parameters={
            "r_ohm": r,
            "c_f": c,
            "f_start_hz": f_start,
            "f_stop_hz": f_stop,
            "points_per_decade": points_per_decade,
        },
        notes=["无源 RC 网络；AC 分析直接给出幅频/相频特性。"],
    )


def build_opamp_case(
    *,
    vcc: float = 5.0,
    rf: float = 91000.0,
    rg: float = 10000.0,
    vin_dc: float = 0.1,
    ac_freq: float = 1000.0,
    open_loop_gain: float = 1e5,
    pole_hz: float = 10.0,
) -> SimulationCase:
    rpole = 1000.0
    cpole = 1.0 / (2.0 * 3.141592653589793 * pole_hz * rpole)
    netlist = f"""* M4.3.3 op-amp non-inverting amplifier
VCC vcc 0 DC {vcc:g}
VIN inp 0 DC {vin_dc:g} AC 1
Rg inn 0 {rg:g}
Rf out inn {rf:g}
X1 inp inn out vcc 0 OPAMP
Rload out 0 10k
.subckt OPAMP inp inn out vcc vee
Rin inp inn 1Meg
E1 mid 0 inp inn {open_loop_gain:g}
Rpole mid n1 {rpole:g}
Cpole n1 0 {cpole:g}
Bout out 0 V = min(max(V(n1), V(vee)+0.05), V(vcc)-0.05)
.ends
.options reltol=1e-3 abstol=1e-9 vntol=1e-4
.control
op
print v(out)
ac dec 100 10 1Meg
wrdata opamp_ac.csv vdb(out)
tran 1u 2m
wrdata opamp_tran.csv v(out)
.endc
.end
"""
    return SimulationCase(
        case_id="spice_opamp_noninverting",
        title="运放非反相放大：增益与输出范围",
        analysis="ac",
        netlist=netlist,
        models=[OPAMP_MODEL],
        run_parameters={
            "vcc_v": vcc,
            "rf_ohm": rf,
            "rg_ohm": rg,
            "vin_dc_v": vin_dc,
            "ac_freq_hz": ac_freq,
            "open_loop_gain": open_loop_gain,
            "pole_hz": pole_hz,
            "cpole_f": cpole,
        },
        notes=[
            "行为级运放：开环增益 1e5、主极点 10Hz，GBW≈1MHz。",
            f"反馈网络 Rf={rf:g}Ω、Rg={rg:g}Ω，闭环增益≈{1 + rf / rg:.3f}。",
        ],
    )


def build_buck_case(
    *,
    vin: float = 5.0,
    vout_target: float = 3.3,
    fsw: float = 500000.0,
    l: float = 10e-06,
    cout: float = 100e-06,
    rload: float = 6.6,
    stop_time: float = 5e-03,
    step_time: float = 20e-09,
) -> SimulationCase:
    duty = vout_target / vin
    period = 1.0 / fsw
    ton = duty * period
    netlist = f"""* M4.3.3 buck converter with ideal switch
VIN in 0 DC {vin:g}
Vpwm pwm 0 PULSE(0 5 0 1n 1n {ton:g} {period:g})
S1 in sw pwm 0 SWBUCK
.model SWBUCK SW(Ron=0.05 Roff=1Meg Vt=2.5)
D1 0 sw DFREE
.model DFREE D(Is=1e-8 N=0.5 Rs=0.05)
Vsen sw lx 0
L1 lx out {l:g}
C1 out 0 {cout:g}
Rload out 0 {rload:g}
.ic V(out)=0
.options reltol=1e-3 abstol=1e-9 vntol=1e-4
.control
set wr_singlescale
set wr_vecnames
tran {step_time:g} {stop_time:g}
wrdata buck.csv v(out) i(Vsen) v(sw)
.endc
.end
"""
    return SimulationCase(
        case_id="spice_buck_basic",
        title="基础 Buck：输入输出、纹波与电感电流",
        analysis="tran",
        netlist=netlist,
        models=[BUCK_MODEL],
        run_parameters={
            "vin_v": vin,
            "vout_target_v": vout_target,
            "fsw_hz": fsw,
            "duty": duty,
            "l_h": l,
            "cout_f": cout,
            "rload_ohm": rload,
            "stop_time_s": stop_time,
            "step_time_s": step_time,
        },
        notes=[
            "开关、二极管、电感、电容为理想化/简化模型，用于验证基本变换与纹波趋势。",
            "未包含开关损耗、驱动损耗与环路稳定性。",
        ],
    )


ALL_BUILDERS = {
    "spice_555_led": build_555_case,
    "spice_rc_lowpass": build_rc_case,
    "spice_opamp_noninverting": build_opamp_case,
    "spice_buck_basic": build_buck_case,
}


__all__ = [
    "ALL_BUILDERS",
    "BEHAVIORAL_MODEL",
    "BUCK_MODEL",
    "LED_MODEL",
    "NE555_MODEL",
    "OPAMP_MODEL",
    "build_555_case",
    "build_buck_case",
    "build_opamp_case",
    "build_rc_case",
]
