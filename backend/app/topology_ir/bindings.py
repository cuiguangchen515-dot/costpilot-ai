"""M3.4 已核验的 NE555 真实库引脚绑定（只读证据快照）。

引脚编号来自 M3.1 ``NE555_PIN_ROLES`` 与 M3.4 真实工程验证：
U1 为 NE555，R/C 为两端器件，LED 引脚 1=A、2=K。
本文件只用于演示 Topology IR → NetlistPlan 的转换契约，
不代表 M4.2 已经完成器件选型或 EDA 执行。
"""
from __future__ import annotations

from .netlist import ModuleBinding

NE555_REAL_PIN_BINDING: list[ModuleBinding] = [
    ModuleBinding(
        module_id="U1",
        refdes="U1",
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
    ),
    ModuleBinding(module_id="R1", refdes="R1", pin_map={"P1": "1", "P2": "2"}),
    ModuleBinding(module_id="R2", refdes="R2", pin_map={"P1": "1", "P2": "2"}),
    ModuleBinding(module_id="R3", refdes="R3", pin_map={"P1": "1", "P2": "2"}),
    ModuleBinding(module_id="C1", refdes="C1", pin_map={"P1": "1", "P2": "2"}),
    ModuleBinding(module_id="C2", refdes="C2", pin_map={"P1": "1", "P2": "2"}),
    ModuleBinding(module_id="LED1", refdes="LED1", pin_map={"A": "1", "K": "2"}),
]

__all__ = ["NE555_REAL_PIN_BINDING"]
