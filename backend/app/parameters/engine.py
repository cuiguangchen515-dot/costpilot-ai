"""参数计算引擎入口：Topology IR → CalculationReport。

- 从 Topology IR 的 ``conditions`` / ``parameters`` 提取数值与文本输入；
- 设计输入（元件取值、器件参数）必须显式给出 ``DesignInput``，带来源；
- 不修改输入对象；同一输入 + 同一引擎版本必须得到同一 ``report_sha256``。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

from app.topology_ir import TopologyIR

from .calculators import CRITICAL_UNKNOWNS, Calc, calculator_for
from .models import (
    PARAMETER_ENGINE_VERSION,
    CalculationReport,
    ConstraintCheck,
    DesignInput,
)

ENGINE_LIMITATIONS = (
    "M4.3.1 只做参数计算，不做真实器件选型（M4.3.2）、SPICE 仿真（M4.3.3）或方案比较（M4.3.4）。",
    "所有取值按 E12 标称系列选择；实际精度取决于器件容差与工作条件。",
    "器件相关参数（热阻、GBW、Rds(on)、Vgs(th)、dropout）必须由后续选型提供真实数据；缺失时保持 UNKNOWN。",
)


def topology_inputs(ir: TopologyIR) -> dict[str, Any]:
    """提取 Topology IR 中已确定的输入（UNKNOWN/NOT_APPLICABLE 不进入计算）。"""
    merged: dict[str, Any] = {}
    for payload in (ir.conditions, ir.parameters):
        for key, param in payload.items():
            if param.status in ("UNKNOWN", "NOT_APPLICABLE"):
                continue
            if param.value is None:
                continue
            merged[key] = param.value
    return merged


def _canonical(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _input_sha256(inputs: Mapping[str, Any], design: Mapping[str, DesignInput]) -> str:
    payload = {
        "inputs": inputs,
        "design": {
            key: {"value": item.value, "unit": item.unit, "source": item.source}
            for key, item in sorted(design.items())
        },
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _status(results, constraints, missing, unknowns, family_id: str) -> str:
    hard_fail = any(c.status == "FAIL" and c.severity == "HARD" for c in constraints)
    soft_fail = any(c.status == "FAIL" and c.severity == "SOFT" for c in constraints)
    if hard_fail:
        return "UNSUPPORTED"
    if missing:
        return "NEEDS_INPUT"
    if soft_fail:
        return "VALIDATION_FAILED"
    critical = set(CRITICAL_UNKNOWNS.get(family_id, ()))
    unknown_names = {r.name for r in results if r.status == "UNKNOWN"}
    if critical & unknown_names:
        return "UNKNOWN"
    if not any(r.status == "OK" for r in results):
        return "UNKNOWN"
    return "PASS"


def calculate_from_inputs(
    family_id: str,
    inputs: Mapping[str, Any],
    design: Mapping[str, DesignInput] | None = None,
    *,
    family_version: str = "1.0.0",
    topology_sha256: str = "",
) -> CalculationReport:
    """对独立输入执行计算（测试与脚本可直接调用）。"""
    design = dict(design or {})
    calculator = calculator_for(family_id)
    if calculator is None:
        constraints = [
            ConstraintCheck(
                check_id="ENGINE.FAMILY_SUPPORTED",
                description=f"M4.3.1 是否覆盖拓扑族 {family_id}",
                status="FAIL",
                severity="HARD",
                actual=0.0,
                limit=1.0,
                basis="M4.3.1 只覆盖九个已登记拓扑族",
            )
        ]
        return CalculationReport(
            family_id=family_id,
            family_version=family_version,
            topology_sha256=topology_sha256,
            input_sha256=_input_sha256(inputs, design),
            status="UNSUPPORTED",
            constraints=constraints,
            limitations=list(ENGINE_LIMITATIONS),
        ).finalized()

    context = Calc(inputs, design)
    calculator(context)
    out = context.out
    status = _status(out.results, out.constraints, out.missing, out.unknowns, family_id)
    report = CalculationReport(
        family_id=family_id,
        family_version=family_version,
        topology_sha256=topology_sha256,
        input_sha256=_input_sha256(inputs, design),
        status=status,  # type: ignore[arg-type]
        results=out.results,
        constraints=out.constraints,
        missing_inputs=out.missing,
        unknowns=out.unknowns,
        assumptions=out.assumptions,
        design_inputs=out.design_inputs,
        limitations=[*out.limitations, *ENGINE_LIMITATIONS],
    )
    return report.finalized()


def calculate(
    topology_ir: TopologyIR,
    design: Mapping[str, DesignInput] | None = None,
) -> CalculationReport:
    if not isinstance(topology_ir, TopologyIR):
        raise TypeError("calculate expects a TopologyIR")
    sha_before = topology_ir.sha256()
    inputs = topology_inputs(topology_ir)
    if topology_ir.status != "SUPPORTED":
        # NEEDS_INPUT/UNSUPPORTED 拓扑不进入参数计算，避免把缺失参数当确定值。
        report = CalculationReport(
            family_id=topology_ir.family_id,
            family_version=topology_ir.family_version,
            topology_sha256=sha_before,
            input_sha256=_input_sha256(inputs, dict(design or {})),
            status="NEEDS_INPUT" if topology_ir.status == "NEEDS_INPUT" else "UNSUPPORTED",
            missing_inputs=[item.name for item in topology_ir.missing],
            constraints=[
                ConstraintCheck(
                    check_id="ENGINE.TOPOLOGY_STATUS",
                    description="只有 SUPPORTED 的 Topology IR 才允许参数计算",
                    status="FAIL",
                    severity="HARD",
                    actual=0.0,
                    limit=1.0,
                    basis=f"topology status={topology_ir.status}",
                )
            ]
            if topology_ir.status == "UNSUPPORTED"
            else [],
            limitations=list(ENGINE_LIMITATIONS),
        ).finalized()
        if topology_ir.sha256() != sha_before:
            raise RuntimeError("Topology IR mutated during calculation")
        return report
    report = calculate_from_inputs(
        topology_ir.family_id,
        inputs,
        design,
        family_version=topology_ir.family_version,
        topology_sha256=sha_before,
    )
    if topology_ir.sha256() != sha_before:
        raise RuntimeError("Topology IR mutated during calculation")
    return report


__all__ = [
    "ENGINE_LIMITATIONS",
    "PARAMETER_ENGINE_VERSION",
    "calculate",
    "calculate_from_inputs",
    "topology_inputs",
]
