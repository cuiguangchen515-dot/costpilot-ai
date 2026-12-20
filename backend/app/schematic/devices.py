"""真实 EDA 库器件快照（M4.4.1）。

数据来源（全部为真实执行，禁止手改 UUID）：
- 系统库快照：``backend/app/planning/catalog/eda_library_snapshot.json``
  （M3.1 由 ``lib_Device.search/get`` + ``lib_Symbol/Footprint.getGeometry`` 导出）；
- 本次 M4.4.1 只读探针：``scripts/m4_4_1/out/probe/*.json`` 与
  ``scripts/m4_4_1/out/probe/logs/*.json``（JLCEDA Pro 4.1.126 真实调用）。

每个器件的 device/symbol/footprint UUID 与引脚编号均可在上述证据中逐项核对。
"""
from __future__ import annotations

from .models import PadInfo, PinInfo, RealDevice

LIB = "0819f05c4eef4c71ace90d822a990e87"

CATALOG_EVIDENCE = "backend/app/planning/catalog/eda_library_snapshot.json"
PROBE_EVIDENCE = "scripts/m4_4_1/out/probe"


def _pads(numbers: list[str]) -> list[PadInfo]:
    return [PadInfo(number=n) for n in numbers]


DEVICES: dict[str, RealDevice] = {
    "NE555": RealDevice(
        key="NE555",
        role="timer_555",
        device_uuid="bb2944d37c55416a94f53e227fa1cdda",
        library_uuid=LIB,
        symbol_uuid="51b1598e82924db880217657cce65915",
        footprint_uuid="9dc8c3c77596437188be634a9fd884fc",
        symbol_name="NE555",
        footprint_name="SOP-8_L5.0-W4.0-P1.27-LS6.0-BL",
        value="NE555",
        manufacturer_part="NE555",
        supplier_part="C504549",
        pins=[
            PinInfo(number="1", name="GND"),
            PinInfo(number="2", name="TRIG"),
            PinInfo(number="3", name="OUT"),
            PinInfo(number="4", name="RESET"),
            PinInfo(number="5", name="CONT"),
            PinInfo(number="6", name="THRES"),
            PinInfo(number="7", name="DISCH"),
            PinInfo(number="8", name="VCC"),
        ],
        pads=_pads([str(i) for i in range(1, 9)]),
        source="CATALOG",
        evidence=[f"{CATALOG_EVIDENCE}#devices[NE555]"],
    ),
    "R_68K": RealDevice(
        key="R_68K",
        role="resistor",
        device_uuid="e8000dce1bc2400bac62fc70285942f1",
        library_uuid=LIB,
        symbol_uuid="c35565ef5fa14e11b86d00f8339d680f",
        footprint_uuid="50b4943912284dab97752312e589e9e2",
        symbol_name="0603WAF6802T5E",
        footprint_name="R0603",
        value="68k",
        manufacturer_part="0603WAF6802T5E",
        supplier_part="C23231",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="CATALOG",
        evidence=[f"{CATALOG_EVIDENCE}#devices[RES_68K_0603]"],
    ),
    "R_270": RealDevice(
        key="R_270",
        role="resistor",
        device_uuid="853780fef72040c8b424be8bd226b5ca",
        library_uuid=LIB,
        symbol_uuid="4fbfa8f559404b878d77b2683571337c",
        footprint_uuid="50b4943912284dab97752312e589e9e2",
        symbol_name="RC0603FR-07270RL",
        footprint_name="R0603",
        value="270",
        manufacturer_part="RC0603FR-07270RL",
        supplier_part="C137754",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="LIVE_EDA",
        evidence=[f"{PROBE_EVIDENCE}/r270_details.json#items.R_270_FR"],
    ),
    "R_10K": RealDevice(
        key="R_10K",
        role="resistor",
        device_uuid="798253e4f8fb49a99618d2f46be2770d",
        library_uuid=LIB,
        symbol_uuid="aa93c98b018e43aea3252ed13380ab14",
        footprint_uuid="50b4943912284dab97752312e589e9e2",
        symbol_name="RC0603FR-0710KP",
        footprint_name="R0603",
        value="10k",
        manufacturer_part="RC0603FR-0710KP",
        supplier_part="C859094",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="CATALOG",
        evidence=[f"{CATALOG_EVIDENCE}#devices[RES_10K_0603]"],
    ),
    "R_91K": RealDevice(
        key="R_91K",
        role="resistor",
        device_uuid="74af14db59f34cbaadb7954c84acb37c",
        library_uuid=LIB,
        symbol_uuid="7c97deb7aacd4341af7eb3c41b482278",
        footprint_uuid="50b4943912284dab97752312e589e9e2",
        symbol_name="RC0603FR-0791KL",
        footprint_name="R0603",
        value="91k",
        manufacturer_part="RC0603FR-0791KL",
        supplier_part="C137671",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="LIVE_EDA",
        evidence=[f"{PROBE_EVIDENCE}/extra_details.json#items.R_91K_FR"],
    ),
    "C_6U8": RealDevice(
        key="C_6U8",
        role="capacitor",
        device_uuid="a91075141d814b2387f2ceb12f322b0d",
        library_uuid=LIB,
        symbol_uuid="cb8ba5d24ec6460396d890841e70eacd",
        footprint_uuid="ccb32feceadc4298b406326a506ce8e7",
        symbol_name="C2012X5R1A685K085AB",
        footprint_name="C0805",
        value="6.8uF",
        manufacturer_part="C2012X5R1A685K085AB",
        supplier_part="C3908399",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="LIVE_EDA",
        evidence=[f"{PROBE_EVIDENCE}/passive_details.json#items.C_6U8_0805"],
    ),
    "C_10N": RealDevice(
        key="C_10N",
        role="capacitor",
        device_uuid="ba0ef844dedf4abe96b23ed2bec15b20",
        library_uuid=LIB,
        symbol_uuid="31eb325c21004af688adb424f5801a60",
        footprint_uuid="76d6c29a47804db487f8a92b2621751b",
        symbol_name="0603B103K500NT",
        footprint_name="C0603",
        value="10nF",
        manufacturer_part="0603B103K500NT",
        supplier_part="C57112",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="CATALOG",
        evidence=[f"{CATALOG_EVIDENCE}#devices[CAP_10NF_0603]"],
    ),
    "C_15N": RealDevice(
        key="C_15N",
        role="capacitor",
        device_uuid="30591fb2299846f8afa74b03c76dad76",
        library_uuid=LIB,
        symbol_uuid="0b9c5c1a112c41b5bc97649becffa1a4",
        footprint_uuid="76d6c29a47804db487f8a92b2621751b",
        symbol_name="GRM188R72A153MAC4D",
        footprint_name="C0603",
        value="15nF",
        manufacturer_part="GRM188R72A153MAC4D",
        supplier_part="C6261804",
        pins=[PinInfo(number="1", name="1"), PinInfo(number="2", name="2")],
        pads=_pads(["1", "2"]),
        source="LIVE_EDA",
        evidence=[f"{PROBE_EVIDENCE}/passive_details.json#items.C_15N_0603"],
    ),
    "LED_RED": RealDevice(
        key="LED_RED",
        role="led",
        device_uuid="044668f4d8a64015bfbf32f95a0f5c4c",
        library_uuid=LIB,
        symbol_uuid="bcddfae8744546fc94f42ec3b23dc337",
        footprint_uuid="2b6174e0f2f64c5da0cc3871989f25ee",
        symbol_name="KT-0603R",
        footprint_name="LED-SMD_L1.6-W0.8-R-RD",
        value="RED",
        manufacturer_part="KT-0603R",
        supplier_part="C2286",
        pins=[PinInfo(number="1", name="A"), PinInfo(number="2", name="K")],
        pads=_pads(["1", "2"]),
        source="CATALOG",
        evidence=[f"{CATALOG_EVIDENCE}#devices[LED_RED_0603]"],
    ),
    "OPAMP_TLV9061": RealDevice(
        key="OPAMP_TLV9061",
        role="opamp",
        device_uuid="3ad9057f8b9f40d3add39140588b21a4",
        library_uuid=LIB,
        symbol_uuid="cd020ec33a7248be8b433da0d7c0091a",
        footprint_uuid="11f404b5e20a48df850f14d191e6df11",
        symbol_name="TLV9061IDBVR-TUDI",
        footprint_name="SOT-23-5_L3.0-W1.5-P0.95-LS2.8-BL",
        value="TLV9061",
        manufacturer_part="TLV9061IDBVR-TUDI",
        supplier_part="C56395567",
        pins=[
            PinInfo(number="1", name="OUT"),
            PinInfo(number="2", name="V-"),
            PinInfo(number="3", name="IN +"),
            PinInfo(number="4", name="IN -"),
            PinInfo(number="5", name="V+"),
        ],
        pads=_pads(["1", "2", "3", "4", "5"]),
        source="LIVE_EDA",
        evidence=[f"{PROBE_EVIDENCE}/opamp_details.json#items.TLV9061IDBVR_TUDI"],
    ),
}


def device(key: str) -> RealDevice:
    try:
        return DEVICES[key]
    except KeyError as exc:
        raise KeyError(f"unknown real device: {key}") from exc


__all__ = ["DEVICES", "LIB", "device"]
