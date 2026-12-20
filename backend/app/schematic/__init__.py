"""M4.4.1 真实器件绑定：Topology IR → NetlistPlan → SchematicPlan。

不执行 EDA 写操作；所有 UUID/引脚来自真实库捕获（见 ``devices.py``）。
"""
from __future__ import annotations

from .binder import bind_case
from .cases import CASE_555, CASE_OPAMP, CASE_RC, CASES, BindingCase
from .devices import DEVICES, LIB, device
from .models import (
    PLAN_VERSION,
    SCHEMA_VERSION,
    BindingResult,
    BindingSpec,
    BoundPin,
    PadInfo,
    PinInfo,
    Placement,
    RealDevice,
    SchematicComponent,
    SchematicPlan,
)

__all__ = [
    "CASES",
    "CASE_555",
    "CASE_OPAMP",
    "CASE_RC",
    "DEVICES",
    "LIB",
    "PLAN_VERSION",
    "SCHEMA_VERSION",
    "BindingCase",
    "BindingResult",
    "BindingSpec",
    "BoundPin",
    "PadInfo",
    "PinInfo",
    "Placement",
    "RealDevice",
    "SchematicComponent",
    "SchematicPlan",
    "bind_case",
    "device",
]
