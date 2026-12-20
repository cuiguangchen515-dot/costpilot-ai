"""M4.3.3 SPICE 仿真引擎（ngspice 行为级案例）。

四个案例：555 LED、RC 低通、运放非反相、基础 Buck。
每个案例保存网表、模型来源/版本、运行参数、原始输出、测量结果与失败原因。
"""
from __future__ import annotations

from .analysis import analyze_case, read_wrdata
from .cases import (
    ALL_BUILDERS,
    BEHAVIORAL_MODEL,
    BUCK_MODEL,
    LED_MODEL,
    NE555_MODEL,
    OPAMP_MODEL,
    build_555_case,
    build_buck_case,
    build_opamp_case,
    build_rc_case,
)
from .models import (
    SPICE_ENGINE_VERSION,
    Measurement,
    ModelRef,
    SimulationBundle,
    SimulationCase,
    SimulationResult,
)
from .runner import ENGINE, find_ngspice, ngspice_version, run_all, run_case

__all__ = [
    "ALL_BUILDERS",
    "BEHAVIORAL_MODEL",
    "BUCK_MODEL",
    "ENGINE",
    "LED_MODEL",
    "Measurement",
    "ModelRef",
    "NE555_MODEL",
    "OPAMP_MODEL",
    "SPICE_ENGINE_VERSION",
    "SimulationBundle",
    "SimulationCase",
    "SimulationResult",
    "analyze_case",
    "build_555_case",
    "build_buck_case",
    "build_opamp_case",
    "build_rc_case",
    "find_ngspice",
    "ngspice_version",
    "read_wrdata",
    "run_all",
    "run_case",
]
