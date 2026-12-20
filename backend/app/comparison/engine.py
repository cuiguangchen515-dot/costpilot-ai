"""多目标方案比较引擎。

流程：
1. 硬约束（含必要保护电路）先于评分；任一 FAIL → INELIGIBLE；
2. 硬约束 UNKNOWN → UNKNOWN，不参与推荐；
3. 仅在 ELIGIBLE 选项之间做 min-max 归一化，避免被淘汰方案拉偏尺度；
4. 软目标按权重加权；未知软目标不按 0 或满分处理，coverage 过低不可推荐；
5. 推荐分数最高者，同分按 option_id 字典序，保证确定性。
"""
from __future__ import annotations

from typing import Iterable

from .models import (
    OBJECTIVE_META,
    OBJECTIVE_ORDER,
    ComparisonReport,
    ComparisonRequirement,
    HardConstraint,
    OptionAssessment,
    OptionData,
    ScoreEntry,
    WeightProfile,
)

LIMITATIONS = (
    "硬约束失败不可被成本或其他软目标抵消；被淘汰方案仍保留在报告中。",
    "BOM 成本、PCB 面积为估算值，最终以实际报价与布局为准。",
    "未知软目标不按 0 或满分处理；coverage 低于 60% 的方案不推荐。",
    "比较结果依赖输入数据与权重；必须结合 M4.3.3 仿真与 M4.4 真实 EDA 验证。",
)

MIN_COVERAGE = 0.60


def _protection_constraints(
    requirement: ComparisonRequirement, option: OptionData
) -> list[HardConstraint]:
    checks: list[HardConstraint] = []
    for name in requirement.required_protections:
        present = option.protections.get(name)
        if present is True:
            status, actual = "PASS", "present"
        else:
            status, actual = "FAIL", "missing"
        checks.append(
            HardConstraint(
                constraint_id=f"PROTECTION_{name}",
                description=f"必要保护电路：{name}",
                status=status,  # type: ignore[arg-type]
                requirement="必须存在，不得为降本而删除",
                actual=actual,
                basis="M4.3.4 硬约束：保护电路不可被优化掉",
            )
        )
    return checks


def _normalize(
    objective: str, value: float | None, low: float, high: float
) -> float | None:
    if value is None:
        return None
    if high == low:
        return 1.0
    direction = OBJECTIVE_META[objective]["direction"]
    if direction == "lower_better":
        return (high - value) / (high - low)
    return (value - low) / (high - low)


def compare(
    requirement: ComparisonRequirement,
    options: Iterable[OptionData],
    profile: WeightProfile,
) -> ComparisonReport:
    options = list(options)
    if not options:
        raise ValueError("comparison requires at least one option")

    # 1) 硬约束 + 保护电路
    hard_results: dict[str, tuple[list[str], list[str], str]] = {}
    for option in options:
        constraints = list(option.hard_constraints) + _protection_constraints(requirement, option)
        failures = [
            f"{item.constraint_id}: {item.description} (actual={item.actual}, "
            f"requirement={item.requirement})"
            for item in constraints
            if item.status == "FAIL"
        ]
        unknowns = [
            f"{item.constraint_id}: {item.description}（{item.basis}）"
            for item in constraints
            if item.status == "UNKNOWN"
        ]
        if failures:
            status = "INELIGIBLE"
        elif unknowns:
            status = "UNKNOWN"
        else:
            status = "ELIGIBLE"
        hard_results[option.option_id] = (failures, unknowns, status)

    eligible = [option for option in options if hard_results[option.option_id][2] == "ELIGIBLE"]

    # 2) 仅在 ELIGIBLE 之间计算 min/max
    bounds: dict[str, tuple[float, float]] = {}
    for objective in OBJECTIVE_ORDER:
        values = [
            option.metrics[objective]
            for option in eligible
            if option.metrics.get(objective) is not None
        ]
        if values:
            bounds[objective] = (min(values), max(values))  # type: ignore[arg-type]

    # 3) 评分
    assessments: list[OptionAssessment] = []
    total_weight = sum(profile.weights.values())
    for option in options:
        failures, unknowns, status = hard_results[option.option_id]
        scores: list[ScoreEntry] = []
        known_weight = 0.0
        weighted_sum = 0.0
        for objective in OBJECTIVE_ORDER:
            weight = profile.weights.get(objective, 0.0)
            if weight <= 0:
                continue
            raw = option.metrics.get(objective)
            normalized = None
            if raw is not None and objective in bounds:
                low, high = bounds[objective]
                normalized = _normalize(objective, raw, low, high)
                if normalized is not None:
                    normalized = min(1.0, max(0.0, normalized))
            contribution = weight * normalized if normalized is not None else None
            if normalized is not None:
                known_weight += weight
                weighted_sum += contribution  # type: ignore[operator]
            scores.append(
                ScoreEntry(
                    objective=objective,
                    label=OBJECTIVE_META[objective]["label"],
                    raw=raw,
                    unit=OBJECTIVE_META[objective]["unit"],
                    direction=OBJECTIVE_META[objective]["direction"],
                    normalized=normalized,
                    weight=weight,
                    contribution=contribution,
                    known=normalized is not None,
                    basis="min-max 归一化（仅 ELIGIBLE 方案；超出范围截断到 0–1）"
                    if normalized is not None else "缺少该目标数据，未计入加权",
                )
            )
        coverage = known_weight / total_weight if total_weight else 0.0
        weighted_score = weighted_sum / known_weight if known_weight else None
        if status == "ELIGIBLE" and coverage < MIN_COVERAGE:
            status = "UNKNOWN"
            unknowns = unknowns + [
                f"软目标覆盖率 {coverage:.1%} 低于 {MIN_COVERAGE:.0%}，不参与推荐"
            ]
        assessments.append(
            OptionAssessment(
                option_id=option.option_id,
                family_id=option.family_id,
                title=option.title,
                status=status,  # type: ignore[arg-type]
                hard_failures=failures,
                hard_unknowns=unknowns,
                scores=scores,
                weighted_score=weighted_score,
                coverage=coverage,
                pros=list(option.pros),
                cons=list(option.cons),
                unknowns=list(option.unknowns),
                risks=list(option.risks),
                notes=list(option.notes) + (
                    ["INELIGIBLE：评分仅供参考，不参与排名"]
                    if status == "INELIGIBLE" else []
                ),
            )
        )

    # 4) 推荐
    rankable = [item for item in assessments if item.status == "ELIGIBLE"]
    rankable.sort(key=lambda item: (-(item.weighted_score or 0.0), item.option_id))
    ranking = [item.option_id for item in rankable]
    recommended = ranking[0] if ranking else None
    for item in assessments:
        item.recommended = item.option_id == recommended

    if recommended is not None:
        status = "PASS"
    elif any(item.status == "UNKNOWN" for item in assessments):
        status = "UNKNOWN"
    else:
        status = "NO_ELIGIBLE"

    report = ComparisonReport(
        requirement=requirement,
        profile=profile,
        status=status,  # type: ignore[arg-type]
        options=assessments,
        ranking=ranking,
        recommended_option_id=recommended,
        limitations=list(LIMITATIONS),
    )
    return report.finalized()


__all__ = ["LIMITATIONS", "MIN_COVERAGE", "compare"]
