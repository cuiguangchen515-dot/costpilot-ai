"""M4.1 指标：Evidence 覆盖率、状态/字段指标、Held-out 与确定性。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .schema import RequirementIR


@dataclass
class MetricResult:
    name: str
    numerator: int
    denominator: int
    value: float | None
    passed: bool
    scenarios: list[str] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "numerator": self.numerator,
            "denominator": self.denominator,
            "value": self.value,
            "passed": self.passed,
            "scenarios": self.scenarios,
            "failures": self.failures,
            "detail": self.detail,
        }


def _evidence_ids(ir: RequirementIR) -> set[str]:
    return {item.evidence_id for item in ir.evidence}


def _span_valid(ir: RequirementIR, text: str, evidence_id: str) -> bool:
    for evidence in ir.evidence:
        if evidence.evidence_id != evidence_id:
            continue
        start, end = evidence.span
        return 0 <= start <= end <= len(text) and text[start:end] == evidence.matched_text
    return False


def field_meets_coverage(ir: RequirementIR, text: str, path: str) -> bool:
    item = ir.design_requirements.get(path)
    if item is None:
        return False
    known = _evidence_ids(ir)
    if item.value_status == "EXPLICIT":
        return bool(item.evidence_ids) and all(
            eid in known and _span_valid(ir, text, eid) for eid in item.evidence_ids
        )
    if item.value_status == "DERIVED":
        if not item.derivation_rule_id:
            return False
        inputs = item.derivation_input_evidence_ids or item.evidence_ids
        return bool(inputs) and all(eid in known for eid in inputs)
    if item.value_status == "ASSUMED":
        return bool(item.assumption_id and item.assumption_basis)
    if item.value_status == "UNKNOWN":
        return bool(item.unknown_reason)
    if item.value_status == "NOT_APPLICABLE":
        return bool(item.not_applicable_reason)
    return False


def evidence_coverage(ir: RequirementIR, text: str, scenario: str = "") -> MetricResult:
    paths = sorted(ir.design_requirements)
    good = [path for path in paths if field_meets_coverage(ir, text, path)]
    failures = [
        {"scenario": scenario, "path": path, "value_status": ir.design_requirements[path].value_status}
        for path in paths
        if path not in good
    ]
    denominator = len(paths)
    numerator = len(good)
    return MetricResult(
        name="evidence_coverage",
        numerator=numerator,
        denominator=denominator,
        value=(numerator / denominator) if denominator else 1.0,
        passed=(numerator == denominator),
        scenarios=[scenario] if scenario else [],
        failures=failures,
    )


def combine_metrics(name: str, metrics: list[MetricResult], *, require_all: bool = True) -> MetricResult:
    numerator = sum(item.numerator for item in metrics)
    denominator = sum(item.denominator for item in metrics)
    failures = [failure for item in metrics for failure in item.failures]
    scenarios = [scenario for item in metrics for scenario in item.scenarios]
    if denominator == 0:
        return MetricResult(name, 0, 0, None, True, scenarios, failures)
    value = numerator / denominator
    passed = (value == 1.0) if require_all else True
    return MetricResult(name, numerator, denominator, value, passed, scenarios, failures)


def required_field_metrics(
    cases: list[dict[str, Any]], name: str = "required_field_precision_recall"
) -> MetricResult:
    """TP/FP/FN 按“正式 required 路径集合”计算。"""
    tp = fp = fn = 0
    failures: list[dict[str, Any]] = []
    for case in cases:
        ir: RequirementIR = case["ir"]
        expected: dict[str, Any] = case.get("required", {})
        predicted = {
            path
            for path, item in ir.design_requirements.items()
            if item.priority in ("classification_required", "planning_required")
            and item.value_status not in ("UNKNOWN", "NOT_APPLICABLE")
        }
        expected_paths = set(expected)
        case_tp = len(predicted & expected_paths)
        case_fp = sorted(predicted - expected_paths)
        case_fn = sorted(expected_paths - predicted)
        tp += case_tp
        fp += len(case_fp)
        fn += len(case_fn)
        if case_fp or case_fn:
            failures.append(
                {"scenario": case.get("id"), "false_positive": case_fp, "false_negative": case_fn}
            )
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return MetricResult(
        name=name,
        numerator=tp,
        denominator=tp + fp + fn,
        value=min(precision, recall),
        passed=(precision >= 0.9 and recall >= 0.9),
        scenarios=[str(case.get("id")) for case in cases],
        failures=failures,
        detail={"tp": tp, "fp": fp, "fn": fn, "precision": round(precision, 4), "recall": round(recall, 4)},
    )


def missing_recall(
    cases: list[dict[str, Any]], name: str = "required_missing_recall"
) -> MetricResult:
    """场景级：该阻断的场景是否被阻断，且缺失路径集合完全一致。"""
    correct = 0
    failures: list[dict[str, Any]] = []
    for case in cases:
        ir: RequirementIR = case["ir"]
        expected = set(case.get("missing", []))
        actual = {item.path for item in ir.missing}
        ok = actual == expected
        correct += 1 if ok else 0
        if not ok:
            failures.append(
                {
                    "scenario": case.get("id"),
                    "expected_missing": sorted(expected),
                    "actual_missing": sorted(actual),
                }
            )
    denominator = len(cases)
    return MetricResult(
        name=name,
        numerator=correct,
        denominator=denominator,
        value=(correct / denominator) if denominator else 1.0,
        passed=(correct == denominator),
        scenarios=[str(case.get("id")) for case in cases],
        failures=failures,
    )


def status_metrics(cases: list[dict[str, Any]], name: str = "status_accuracy") -> MetricResult:
    correct = total = 0
    failures: list[dict[str, Any]] = []
    for case in cases:
        ir: RequirementIR = case["ir"]
        expected = case.get("status", {})
        actual = {
            "classification_status": ir.status.classification_status,
            "parameter_status": ir.status.parameter_status,
            "overall_status": ir.status.overall_status,
        }
        for key, expected_value in expected.items():
            total += 1
            if actual.get(key) == expected_value:
                correct += 1
            else:
                failures.append(
                    {"scenario": case.get("id"), "field": key, "expected": expected_value, "actual": actual.get(key)}
                )
    return MetricResult(
        name=name,
        numerator=correct,
        denominator=total,
        value=(correct / total) if total else 1.0,
        passed=(correct == total),
        scenarios=[str(case.get("id")) for case in cases],
        failures=failures,
    )


def held_out_metrics(
    cases: list[dict[str, Any]], name: str = "held_out_topology_status"
) -> MetricResult:
    correct = 0
    failures: list[dict[str, Any]] = []
    for case in cases:
        ir: RequirementIR = case["ir"]
        family_ok = ir.topology.family == case.get("family")
        status_ok = ir.status.overall_status == case.get("overall")
        if family_ok and status_ok:
            correct += 1
        else:
            failures.append(
                {
                    "scenario": case.get("id"),
                    "expected_family": case.get("family"),
                    "actual_family": ir.topology.family,
                    "expected_overall": case.get("overall"),
                    "actual_overall": ir.status.overall_status,
                }
            )
    denominator = len(cases)
    return MetricResult(
        name=name,
        numerator=correct,
        denominator=denominator,
        value=(correct / denominator) if denominator else 1.0,
        passed=(correct == denominator),
        scenarios=[str(case.get("id")) for case in cases],
        failures=failures,
    )


def unsupported_false_accept(cases: list[dict[str, Any]]) -> MetricResult:
    unsupported = [case for case in cases if case.get("overall") == "UNSUPPORTED"]
    false_accepts = [
        case.get("id")
        for case in unsupported
        if case["ir"].status.overall_status != "UNSUPPORTED"
    ]
    return MetricResult(
        name="unsupported_false_accept_rate",
        numerator=len(false_accepts),
        denominator=len(unsupported),
        value=(len(false_accepts) / len(unsupported)) if unsupported else 0.0,
        passed=not false_accepts,
        scenarios=[str(case.get("id")) for case in unsupported],
        failures=[{"scenario": item} for item in false_accepts],
    )


def determinism_metric(
    texts: list[str], parse, *, repeats: int = 5, name: str = "determinism"
) -> MetricResult:
    """相同输入、相同 rule_set_version 下规范化 IR SHA256 一致率。"""
    consistent = total = 0
    failures: list[dict[str, Any]] = []
    for index, text in enumerate(texts):
        hashes = [parse(text).sha256() for _ in range(repeats)]
        total += repeats
        matched = sum(1 for item in hashes if item == hashes[0])
        consistent += matched
        if matched != repeats:
            failures.append({"scenario": f"text-{index}", "hashes": hashes})
    return MetricResult(
        name=name,
        numerator=consistent,
        denominator=total,
        value=(consistent / total) if total else 1.0,
        passed=(consistent == total),
        scenarios=[f"text-{index}" for index in range(len(texts))],
        failures=failures,
    )


__all__ = [
    "MetricResult",
    "combine_metrics",
    "determinism_metric",
    "evidence_coverage",
    "field_meets_coverage",
    "held_out_metrics",
    "missing_recall",
    "required_field_metrics",
    "status_metrics",
    "unsupported_false_accept",
]
