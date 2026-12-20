"""M4.4.1 三个端到端绑定案例。

案例参数直接采用 M4.3.1 参数计算结果（同一组 R/C 取值），
拓扑结构来自 M4.2 ``timing.astable_555`` / ``analog.lowpass_rc`` /
``analog.opamp_non_inverting``。此处只声明模块→真实器件与引脚绑定，
不执行 EDA 写操作。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.topology_ir import (
    StructuredParam,
    StructuredRequirement,
    TopologyIR,
    generate_from_structured,
)

from .models import BindingSpec, Placement


@dataclass(frozen=True)
class BindingCase:
    case_id: str
    title: str
    function: str
    family_id: str
    params: dict[str, StructuredParam]
    specs: list[BindingSpec]
    external_nets: list[str]
    notes: list[str] = field(default_factory=list)

    def topology_ir(self) -> TopologyIR:
        sr = StructuredRequirement(function=self.function, params=self.params, note=self.title)
        candidate_set = generate_from_structured(sr)
        by_family = {c.family_id: c for c in candidate_set.candidates}
        if self.family_id not in by_family:
            raise ValueError(f"{self.case_id}: family {self.family_id} not produced")
        candidate = by_family[self.family_id]
        if candidate.status != "SUPPORTED" or candidate.topology_ir is None:
            raise ValueError(
                f"{self.case_id}: family {self.family_id} status={candidate.status}, "
                f"missing={[m.name for m in candidate.missing]}"
            )
        return candidate.topology_ir


def _p(x: float, y: float, rotation: int = 0) -> Placement:
    return Placement(x=x, y=y, rotation=rotation)


def _r2() -> dict[str, str]:
    return {"P1": "1", "P2": "2"}


CASE_555 = BindingCase(
    case_id="m4_4_1_555_blinker",
    title="555 LED 闪烁器（M4.3.1: R1=R2=68k, C1=6.8uF, R3=270）",
    function="oscillate_astable",
    family_id="timing.astable_555",
    params={
        "power.rails[0].voltage": StructuredParam(value=5.0, unit="V", evidence_ref="M4.3.1:555 supply"),
        "performance.frequency": StructuredParam(value=1.0, unit="Hz", evidence_ref="M4.3.1:555 frequency"),
        "io.outputs[0].type": StructuredParam(value="LED", evidence_ref="M4.3.1:555 output type"),
        "io.outputs[0].load": StructuredParam(value=10.0, unit="mA", evidence_ref="M4.3.1:555 LED load"),
        "performance.output_current": StructuredParam(value=0.01, unit="A", evidence_ref="M4.3.1:555 LED current"),
    },
    specs=[
        BindingSpec(
            module_id="U1",
            refdes="U1",
            device_key="NE555",
            value="NE555",
            pin_map={
                "VCC": "8",
                "GND": "1",
                "TRIG": "2",
                "OUT": "3",
                "RESET": "4",
                "CONT": "5",
                "THRES": "6",
                "DISCH": "7",
            },
            placement=_p(500, -400),
        ),
        BindingSpec(
            module_id="R1", refdes="R1", device_key="R_68K", value="68k",
            pin_map=_r2(), placement=_p(700, -250),
        ),
        BindingSpec(
            module_id="R2", refdes="R2", device_key="R_68K", value="68k",
            pin_map=_r2(), placement=_p(760, -380),
        ),
        BindingSpec(
            module_id="C1", refdes="C1", device_key="C_6U8", value="6.8uF",
            pin_map=_r2(), placement=_p(620, -560),
        ),
        BindingSpec(
            module_id="C2", refdes="C2", device_key="C_10N", value="10nF",
            pin_map=_r2(), placement=_p(840, -460),
            note="NE555 CONT 旁路，datasheet 推荐 10nF",
        ),
        BindingSpec(
            module_id="R3", refdes="R3", device_key="R_270", value="270",
            pin_map=_r2(), placement=_p(330, -330),
            note="M4.3.1 限流电阻 E12=270Ω",
        ),
        BindingSpec(
            module_id="LED1", refdes="LED1", device_key="LED_RED", value="RED",
            pin_map={"A": "1", "K": "2"}, placement=_p(250, -450),
        ),
    ],
    external_nets=["5V", "GND"],
    notes=["555 拓扑的 OUT/限流电阻/LED 均在板内，外部接口只有 5V 与 GND。"],
)


CASE_RC = BindingCase(
    case_id="m4_4_1_rc_lowpass",
    title="1kHz 无源 RC 低通（M4.3.1: R=10k, C=15nF）",
    function="low_pass_filter",
    family_id="analog.lowpass_rc",
    params={
        "performance.cutoff_frequency": StructuredParam(value=1000.0, unit="Hz", evidence_ref="M4.3.1:RC cutoff"),
        "io.inputs[0].source_impedance": StructuredParam(value=1000.0, unit="ohm", evidence_ref="M4.3.1:RC source"),
        "io.outputs[0].load": StructuredParam(value=100000.0, unit="ohm", evidence_ref="M4.3.1:RC load"),
    },
    specs=[
        BindingSpec(
            module_id="R1", refdes="R1", device_key="R_10K", value="10k",
            pin_map=_r2(), placement=_p(300, -300),
        ),
        BindingSpec(
            module_id="C1", refdes="C1", device_key="C_15N", value="15nF",
            pin_map=_r2(), placement=_p(450, -420),
        ),
    ],
    external_nets=["VIN", "VOUT", "GND"],
    notes=["一阶无源 RC：VIN→R1→VOUT，C1 从 VOUT 到 GND。"],
)


CASE_OPAMP = BindingCase(
    case_id="m4_4_1_opamp_non_inverting",
    title="运放非反相放大（M4.3.1: Rf=91k, Rg=10k, G=10.1）",
    function="amplification",
    family_id="analog.opamp_non_inverting",
    params={
        "power.rails[0].voltage": StructuredParam(value=5.0, unit="V", evidence_ref="M4.3.1:opamp supply"),
        "performance.gain": StructuredParam(value=10.0, evidence_ref="M4.3.1:opamp gain"),
        "io.inputs[0].range": StructuredParam(value={"min": 0.1, "max": 1.0}, unit="V", evidence_ref="M4.3.1:opamp input range"),
        "io.outputs[0].load": StructuredParam(value=100000.0, unit="ohm", evidence_ref="M4.3.1:opamp load"),
    },
    specs=[
        BindingSpec(
            module_id="U1", refdes="U1", device_key="OPAMP_TLV9061", value="TLV9061",
            pin_map={"VINP": "3", "VINN": "4", "VOUT": "1", "VCC": "5", "GND": "2"},
            placement=_p(500, -400),
        ),
        BindingSpec(
            module_id="RF1", refdes="RF1", device_key="R_91K", value="91k",
            pin_map=_r2(), placement=_p(700, -300),
        ),
        BindingSpec(
            module_id="RG1", refdes="RG1", device_key="R_10K", value="10k",
            pin_map=_r2(), placement=_p(700, -500),
        ),
        BindingSpec(
            module_id="C1", refdes="C1", device_key="C_10N", value="10nF",
            pin_map=_r2(), placement=_p(350, -520),
            note="电源去耦 10nF",
        ),
    ],
    external_nets=["VIN", "VOUT", "VCC", "GND"],
    notes=[
        "TLV9061 为单运放 SOT-23-5：1=OUT, 2=V-, 3=IN+, 4=IN-, 5=V+。",
        "非反相增益 G=1+Rf/Rg=1+91k/10k=10.1，闭环带宽约 990kHz。",
    ],
)


CASES: dict[str, BindingCase] = {
    CASE_555.case_id: CASE_555,
    CASE_RC.case_id: CASE_RC,
    CASE_OPAMP.case_id: CASE_OPAMP,
}


__all__ = ["CASE_555", "CASE_OPAMP", "CASE_RC", "CASES", "BindingCase"]
