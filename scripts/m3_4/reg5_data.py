"""REG-5 固定输入：M3.1 NetlistPlan + M3.2 最终布局与真实库器件身份。"""
from __future__ import annotations

from typing import Any

LIBRARY_UUID = "0819f05c4eef4c71ace90d822a990e87"
SCHEMATIC_NAME = "Schematic2"

COMPONENT_SPECS: list[dict[str, Any]] = [
    {
        "refdes": "U1", "library_uuid": LIBRARY_UUID, "library_name": "NE555",
        "device_uuid": "bb2944d37c55416a94f53e227fa1cdda",
        "symbol_uuid": "51b1598e82924db880217657cce65915",
        "footprint_uuid": "9dc8c3c77596437188be634a9fd884fc",
        "supplier_part": "C504549", "value": "NE555",
        "x": 600, "y": -400, "rotation": 0, "mirror": False,
    },
    {
        "refdes": "R1", "library_uuid": LIBRARY_UUID, "library_name": "RC0603FR-0710KP",
        "device_uuid": "798253e4f8fb49a99618d2f46be2770d",
        "symbol_uuid": "aa93c98b018e43aea3252ed13380ab14",
        "footprint_uuid": "50b4943912284dab97752312e589e9e2",
        "supplier_part": "C859094", "value": "10kΩ",
        "x": 720, "y": -330, "rotation": 0, "mirror": False,
    },
    {
        "refdes": "R2", "library_uuid": LIBRARY_UUID, "library_name": "0603WAF6802T5E",
        "device_uuid": "e8000dce1bc2400bac62fc70285942f1",
        "symbol_uuid": "c35565ef5fa14e11b86d00f8339d680f",
        "footprint_uuid": "50b4943912284dab97752312e589e9e2",
        "supplier_part": "C23231", "value": "68kΩ",
        "x": 730, "y": -420, "rotation": 0, "mirror": False,
    },
    {
        "refdes": "R3", "library_uuid": LIBRARY_UUID, "library_name": "0603WAF2200T5E",
        "device_uuid": "5838c5089bf2441c9c491337f593e7a2",
        "symbol_uuid": "aaa6c0757eba43a7ad1266eb75da6572",
        "footprint_uuid": "50b4943912284dab97752312e589e9e2",
        "supplier_part": "C22962", "value": "220Ω",
        "x": 450, "y": -400, "rotation": 180, "mirror": False,
    },
    {
        "refdes": "C1", "library_uuid": LIBRARY_UUID, "library_name": "CL21A106KAYNNNE_C15850",
        "device_uuid": "8c1f4a9e9d204b148b36ce719c891bd1",
        "symbol_uuid": "5f9529790e034d94aefbb6c46308260a",
        "footprint_uuid": "ccb32feceadc4298b406326a506ce8e7",
        "supplier_part": "C15850", "value": "10uF",
        "x": 480, "y": -560, "rotation": 180, "mirror": False,
    },
    {
        "refdes": "C2", "library_uuid": LIBRARY_UUID, "library_name": "0603B103K500NT",
        "device_uuid": "ba0ef844dedf4abe96b23ed2bec15b20",
        "symbol_uuid": "31eb325c21004af688adb424f5801a60",
        "footprint_uuid": "76d6c29a47804db487f8a92b2621751b",
        "supplier_part": "C57112", "value": "10nF",
        "x": 790, "y": -450, "rotation": 180, "mirror": False,
    },
    {
        "refdes": "LED1", "library_uuid": LIBRARY_UUID, "library_name": "KT-0603R",
        "device_uuid": "044668f4d8a64015bfbf32f95a0f5c4c",
        "symbol_uuid": "bcddfae8744546fc94f42ec3b23dc337",
        "footprint_uuid": "2b6174e0f2f64c5da0cc3871989f25ee",
        "supplier_part": "C2286", "value": "KT-0603R",
        "x": 250, "y": -400, "rotation": 0, "mirror": False,
    },
]

BASELINE = {
    "componentCount": 7,
    "pinCount": 20,
    "wireGroupCount": 7,
    "lineCount": 34,
    "diagonalCount": 0,
    "crossingCount": 6,
    "netCount": 7,
    "netPinCount": 20,
}
