"""S1：把 Requirement 绑定到真实 EDA 库器件，并计算 555 外围参数。

所有器件 UUID / 引脚 / 焊盘来自冻结的系统库快照；选型结论附带来源与依据。
选型失败（时序/电流不满足、库映射不一致）会体现在 ComponentPlan.checks 中，
不会静默放行。
"""
from __future__ import annotations

import math

from .library import (
    LibraryCatalog,
    capacitance_farad,
    largest_resistor_at_most,
    nearest_resistor,
    resistance_ohm,
)
from .models import (
    ComponentPlan,
    ComponentSpec,
    ElectricalParams,
    LibraryRef,
    PinPadMapping,
    PinSpec,
    Requirement,
    SelectionAnalysis,
    SelectionCheck,
)

# 555 引脚功能（按真实库符号的引脚编号；名称以库符号为准）
NE555_PIN_ROLES = {
    "1": "GND",
    "2": "TRIG",
    "3": "OUT",
    "4": "RESET",
    "5": "CONT",
    "6": "THRES",
    "7": "DISCH",
    "8": "VCC",
}
_NE555_EXPECTED_NAMES = {
    "1": "GND",
    "2": "TRIG",
    "3": "OUT",
    "4": "RESET",
    "5": "CONT",
    "6": "THRES",
    "7": "DISCH",
    "8": "VCC",
}

# 估算假设（写入 analysis.assumptions）
VOH_MIN_V = 3.3
VOH_MAX_V = 4.0
VF_MIN_V = 1.8
VF_MAX_V = 2.4


def _pin_sort_key(number: str) -> tuple[int, str]:
    return (0, f"{int(number):08d}") if number.isdigit() else (1, number)


def _spec(
    refdes: str,
    role: str,
    device_key: str,
    params: ElectricalParams,
    rationale: str,
    catalog: LibraryCatalog,
    pin_roles: dict[str, str],
    extra_evidence: list[str] | None = None,
    alternates: list[str] | None = None,
) -> ComponentSpec:
    d = catalog.by_key(device_key)
    pins = [
        PinSpec(
            number=p.number,
            name=p.name,
            function_role=pin_roles.get(p.number, "passive"),
            pad_number=p.number,
            side=p.side,
            evidence=f"symbol {d.symbol_uuid} pin {p.number} ({p.name}); footprint {d.footprint_uuid} pad {p.number}",
        )
        for p in sorted(d.pins, key=lambda p: _pin_sort_key(p.number))
    ]
    evidence = [
        f"EDA system library {d.library_uuid} device {d.device_uuid} ({d.manufacturer_part}, {d.supplier_part})",
        f"symbol {d.symbol_uuid} '{d.symbol_name}' pins={d.mapping.symbol_pin_count}",
        f"footprint {d.footprint_uuid} '{d.footprint_name}' pads={d.mapping.footprint_pad_count}",
        f"symbol/footprint numbers_equal={d.mapping.numbers_equal}",
    ]
    if extra_evidence:
        evidence.extend(extra_evidence)
    return ComponentSpec(
        refdes=refdes,
        role=role,
        part_number=d.manufacturer_part,
        manufacturer=d.manufacturer,
        supplier=d.supplier,
        supplier_part=d.supplier_part,
        package=d.prop("Supplier Footprint", d.footprint_name),
        library=LibraryRef(
            library_uuid=d.library_uuid,
            device_uuid=d.device_uuid,
            symbol_uuid=d.symbol_uuid,
            symbol_name=d.symbol_name,
            footprint_uuid=d.footprint_uuid,
            footprint_name=d.footprint_name,
            source="eda_library_snapshot",
        ),
        pins=pins,
        mapping=PinPadMapping(
            symbol_pin_count=d.mapping.symbol_pin_count,
            footprint_pad_count=d.mapping.footprint_pad_count,
            symbol_pin_numbers=d.mapping.symbol_pin_numbers,
            footprint_pad_numbers=d.mapping.footprint_pad_numbers,
            numbers_equal=d.mapping.numbers_equal,
            missing_in_footprint=d.mapping.missing_in_footprint,
            extra_in_footprint=d.mapping.extra_in_footprint,
        ),
        parameters=params,
        selection_rationale=rationale,
        evidence=evidence,
        alternates=alternates or [],
    )


def _resistor_params(d) -> ElectricalParams:
    return ElectricalParams(
        value=d.value_text,
        tolerance=d.prop("Tolerance"),
        power=d.prop("Power(Watts)"),
        voltage_rating=d.prop("Voltage-Supply(Max)"),
        extra={"part_class": d.part_class},
    )


def _capacitor_params(d) -> ElectricalParams:
    return ElectricalParams(
        value=d.value_text,
        tolerance=d.prop("Tolerance"),
        power="",
        voltage_rating=d.prop("Voltage Rating"),
        extra={"temperature_coefficient": d.prop("Temperature Coefficient"), "part_class": d.part_class},
    )


def _led_params(d) -> ElectricalParams:
    return ElectricalParams(
        value=d.value_text,
        tolerance="",
        power=d.prop("Power(Watts)"),
        voltage_rating="",
        extra={
            "color": d.prop("Illumination Color"),
            "forward_voltage": d.prop("Voltage - Forward(Vf)"),
            "forward_current": d.prop("Forward Current"),
            "part_class": d.part_class,
        },
    )


def select_components(req: Requirement, catalog: LibraryCatalog) -> ComponentPlan:
    acc = req.constraints.acceptance
    # 1Hz 的"约"区间取几何中心作为设计目标，避免用区间端点造成偏差
    f_target = math.sqrt(acc.frequency_min_hz * acc.frequency_max_hz)

    r1 = catalog.by_key("RES_10K_0603")
    c1 = catalog.by_key("CAP_10UF_0805")
    c2 = catalog.by_key("CAP_10NF_0603")
    r3 = None
    timer = catalog.by_key("NE555")
    led = catalog.by_key("LED_RED_0603")

    r1_ohm = resistance_ohm(r1)
    c1_f = capacitance_farad(c1)
    r2_ideal = (1.44 / (f_target * c1_f) - r1_ohm) / 2.0
    r2 = nearest_resistor(catalog, r2_ideal)
    r2_ohm = resistance_ohm(r2)

    r3_max = (VOH_MIN_V - VF_MAX_V) / (acc.led_current_min_ma / 1000.0)
    r3 = largest_resistor_at_most(catalog, r3_max)
    r3_ohm = resistance_ohm(r3)

    f_computed = 1.44 / ((r1_ohm + 2.0 * r2_ohm) * c1_f)
    t_high = 0.693 * (r1_ohm + r2_ohm) * c1_f
    t_low = 0.693 * r2_ohm * c1_f
    duty = (r1_ohm + r2_ohm) / (r1_ohm + 2.0 * r2_ohm) * 100.0
    i_min_ma = (VOH_MIN_V - VF_MAX_V) / r3_ohm * 1000.0
    i_max_ma = (VOH_MAX_V - VF_MIN_V) / r3_ohm * 1000.0

    checks: list[SelectionCheck] = []

    def check(cid: str, ok: bool, detail: str) -> None:
        checks.append(SelectionCheck(check_id=cid, status="PASS" if ok else "FAIL", detail=detail))

    check(
        "G1.frequency",
        acc.frequency_min_hz <= f_computed <= acc.frequency_max_hz,
        f"computed {f_computed:.6f}Hz in [{acc.frequency_min_hz:g}, {acc.frequency_max_hz:g}]Hz",
    )
    check(
        "G1.duty",
        acc.duty_min_pct <= duty <= acc.duty_max_pct,
        f"computed {duty:.4f}% in [{acc.duty_min_pct:g}, {acc.duty_max_pct:g}]%",
    )
    check(
        "G1.led_current",
        acc.led_current_min_ma <= i_min_ma and i_max_ma <= acc.led_current_max_ma,
        f"computed {i_min_ma:.4f}-{i_max_ma:.4f}mA in [{acc.led_current_min_ma:g}, {acc.led_current_max_ma:g}]mA",
    )

    # 真实库绑定完整性
    bound = [timer, r1, r2, r3, c1, c2, led]
    check(
        "G1.real_parts",
        all(d.supplier_part and d.device_uuid and d.symbol_uuid and d.footprint_uuid for d in bound),
        "all 7 devices have supplier part, device/symbol/footprint UUID",
    )
    check(
        "G1.pin_pad_mapping",
        all(d.mapping.numbers_equal and d.mapping.symbol_pin_count == d.mapping.footprint_pad_count for d in bound),
        "symbol pin number set equals footprint pad number set for all devices",
    )
    check(
        "G1.parameter_completeness",
        bool(c1.value_text and c1.prop("Voltage Rating") and led.prop("Voltage - Forward(Vf)")),
        "timing capacitor has value/voltage rating; LED has forward voltage",
    )
    check(
        "G1.led_pin_semantics",
        {p.number: p.name for p in led.pins} == {"1": "A", "2": "K"},
        "LED library pins are 1=A (anode), 2=K (cathode)",
    )
    check(
        "G1.timer_pin_names",
        {p.number: p.name for p in timer.pins} == _NE555_EXPECTED_NAMES,
        "NE555 library pin names match datasheet roles for pins 1-8",
    )

    components = [
        _spec(
            "U1",
            "timer",
            "NE555",
            ElectricalParams(value=timer.value_text or "NE555", extra={"function": "astable timer", "pin_count": "8"}),
            "NE555 双极型定时器，SOP-8 封装；系统库真实器件，8 引脚与 8 焊盘按编号一一对应。",
            catalog,
            NE555_PIN_ROLES,
            extra_evidence=[f"symbol pin names: {[(p.number, p.name) for p in timer.pins]}"],
            alternates=["DIP-8 NE555 作为备选，但本案例选用已通过映射核对的 SOP-8。"],
        ),
        _spec(
            "R1",
            "resistor",
            "RES_10K_0603",
            _resistor_params(r1),
            "R1=10kΩ 充电电阻：限制 DISCH 放电电流，并配合 R2/C1 设定振荡频率。",
            catalog,
            {},
        ),
        _spec(
            "R2",
            "resistor",
            r2.key,
            _resistor_params(r2),
            (
                f"由 f=1.44/((R1+2·R2)·C1) 反解，理想 R2={r2_ideal:.1f}Ω；"
                f"库中标准值取最接近的 {r2_ohm:g}Ω，使频率落在验收区间。"
            ),
            catalog,
            {},
        ),
        _spec(
            "R3",
            "resistor",
            r3.key,
            _resistor_params(r3),
            (
                f"LED 限流：VOH(min)={VOH_MIN_V}V、Vf(max)={VF_MAX_V}V、I≥{acc.led_current_min_ma:g}mA "
                f"⇒ R≤{r3_max:.1f}Ω；取库中不超过上限的最大阻值 {r3_ohm:g}Ω。"
            ),
            catalog,
            {},
        ),
        _spec(
            "C1",
            "capacitor",
            "CAP_10UF_0805",
            _capacitor_params(c1),
            "C1=10µF 定时电容：在 1Hz 目标下使 R2 落在 10k–100k 常规范围；选用 0805 X5R 25V 真实器件。",
            catalog,
            {},
            extra_evidence=["alternate LCSC code C2980800 for the same MPN, but its Value/Voltage fields are incomplete"],
            alternates=["C2980800（同型号 CL21A106KAYNNNE，参数字段不完整，未选用）"],
        ),
        _spec(
            "C2",
            "capacitor",
            "CAP_10NF_0603",
            _capacitor_params(c2),
            "C2=10nF 控制端去耦：555 数据手册推荐的 CONT 旁路值，抑制阈值噪声。",
            catalog,
            {},
        ),
        _spec(
            "LED1",
            "led",
            "LED_RED_0603",
            _led_params(led),
            (
                "红色 0603 LED（Vf=1.8–2.4V）：真实库符号引脚 1=A、2=K；"
                "网表按真实引脚名把 A 接到限流电阻、K 接到 GND。"
            ),
            catalog,
            {"1": "A", "2": "K"},
        ),
    ]

    analysis = SelectionAnalysis(
        target_frequency_hz=round(f_target, 6),
        computed_frequency_hz=round(f_computed, 6),
        computed_duty_pct=round(duty, 6),
        t_high_s=round(t_high, 9),
        t_low_s=round(t_low, 9),
        r1_ohm=round(r1_ohm, 6),
        r2_ideal_ohm=round(r2_ideal, 3),
        r2_selected_ohm=round(r2_ohm, 6),
        c1_farad=round(c1_f, 15),
        r3_max_ohm=round(r3_max, 3),
        r3_selected_ohm=round(r3_ohm, 6),
        led_current_min_ma=round(i_min_ma, 6),
        led_current_max_ma=round(i_max_ma, 6),
        assumptions=[
            f"VOH range {VOH_MIN_V}-{VOH_MAX_V} V (5V supply, ~10mA load).",
            f"LED Vf range {VF_MIN_V}-{VF_MAX_V} V from library properties.",
            "555 astable formulas: f=1.44/((R1+2R2)C1), duty=(R1+R2)/(R1+2R2).",
        ],
    )
    return ComponentPlan(components=components, analysis=analysis, checks=checks)


__all__ = ["NE555_PIN_ROLES", "select_components"]
