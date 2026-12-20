"""M4.3.4 多目标方案比较引擎专项测试。

覆盖：硬约束淘汰、保护电路、成本不能抵消硬约束、三种权重、
未知软目标 coverage、无可用方案、确定性与三组案例。
"""
from __future__ import annotations

import pytest

from app.comparison import (
    BLINK_OPTIONS,
    BLINK_REQUIREMENT,
    CASES,
    FILTER_OPTIONS,
    FILTER_REQUIREMENT,
    POWER_OPTIONS,
    POWER_REQUIREMENT,
    ComparisonRequirement,
    HardConstraint,
    OptionData,
    compare,
    default_profiles,
)


def _profile(name: str):
    return next(profile for profile in default_profiles() if profile.name == name)


def _assert_scores_bounded(report) -> None:
    for option in report.options:
        for score in option.scores:
            if score.normalized is not None:
                assert 0.0 <= score.normalized <= 1.0


def test_profiles_sum_to_one() -> None:
    profiles = default_profiles()
    assert {profile.name for profile in profiles} == {"cost_first", "reliability_first", "balanced"}
    for profile in profiles:
        assert sum(profile.weights.values()) == pytest.approx(1.0)


def test_power_case_rejects_ldo_on_thermal() -> None:
    report = compare(POWER_REQUIREMENT, POWER_OPTIONS, _profile("cost_first"))
    ldo = next(option for option in report.options if option.option_id == "power_ldo_ams1117")
    assert ldo.status == "INELIGIBLE"
    assert any("THERMAL" in reason for reason in ldo.hard_failures)
    assert report.recommended_option_id != "power_ldo_ams1117"
    assert report.status == "PASS"


def test_cheapest_cannot_override_hard_constraint() -> None:
    # 构造一个成本极低但热约束失败的选项，成本权重再高也不能推荐它。
    requirement = POWER_REQUIREMENT
    cheap = OptionData(
        option_id="power_cheap_fail",
        family_id="power.ldo_linear",
        title="超低成本但热失败",
        metrics={
            "cost": 0.01,
            "area": 10.0,
            "power_loss": 1.0,
            "efficiency": 60.0,
            "thermal": -20.0,
            "noise_reliability": 0.9,
            "availability": 0.99,
            "complexity": 0.5,
            "manufacturability": 0.99,
            "maintainability": 0.99,
        },
        hard_constraints=[
            HardConstraint(
                constraint_id="THERMAL",
                description="结温超限",
                status="FAIL",
                requirement="Tj≤125°C",
                actual=145.0,
                unit="°C",
                basis="test",
            )
        ],
        protections={"input_capacitor": True, "output_capacitor": True},
    )
    report = compare(requirement, [cheap, *POWER_OPTIONS], _profile("cost_first"))
    assert report.recommended_option_id != "power_cheap_fail"
    cheapest = next(option for option in report.options if option.option_id == "power_cheap_fail")
    assert cheapest.status == "INELIGIBLE"


def test_missing_protection_is_ineligible() -> None:
    requirement = ComparisonRequirement(
        requirement_id="protect",
        text="必须保留输出电容",
        required_protections=["output_capacitor"],
    )
    option = OptionData(
        option_id="no_output_cap",
        family_id="power.ldo_linear",
        title="缺少输出电容",
        metrics={"cost": 0.1},
        hard_constraints=[],
        protections={"input_capacitor": True},
    )
    report = compare(requirement, [option], _profile("balanced"))
    assert report.status == "NO_ELIGIBLE"
    assert report.options[0].status == "INELIGIBLE"
    assert any("PROTECTION_output_capacitor" in reason for reason in report.options[0].hard_failures)


def test_blink_cost_first_picks_discrete() -> None:
    report = compare(BLINK_REQUIREMENT, BLINK_OPTIONS, _profile("cost_first"))
    standard = next(option for option in report.options if option.option_id == "blink_555_standard")
    assert standard.status == "INELIGIBLE"
    assert any("DUTY" in reason for reason in standard.hard_failures)
    assert report.recommended_option_id == "blink_discrete_multivibrator"


def test_blink_reliability_first_picks_555_with_diode() -> None:
    report = compare(BLINK_REQUIREMENT, BLINK_OPTIONS, _profile("reliability_first"))
    assert report.recommended_option_id == "blink_555_steering_diode"


def test_filter_cost_vs_reliability() -> None:
    cost_report = compare(FILTER_REQUIREMENT, FILTER_OPTIONS, _profile("cost_first"))
    reliability_report = compare(FILTER_REQUIREMENT, FILTER_OPTIONS, _profile("reliability_first"))
    high_r = next(option for option in cost_report.options
                  if option.option_id == "filter_passive_rc_high_r")
    assert high_r.status == "INELIGIBLE"
    assert any("LOAD_ERROR" in reason for reason in high_r.hard_failures)
    assert cost_report.recommended_option_id == "filter_passive_rc"
    assert reliability_report.recommended_option_id == "filter_buffered_rc"


def test_unknown_soft_metrics_lower_coverage() -> None:
    requirement = POWER_REQUIREMENT
    blank = OptionData(
        option_id="power_blank_metrics",
        family_id="power.ldo_linear",
        title="缺少软目标数据",
        metrics={},
        hard_constraints=[],
        protections={"input_capacitor": True, "output_capacitor": True},
    )
    report = compare(requirement, [blank], _profile("balanced"))
    option = report.options[0]
    assert option.coverage == 0.0
    assert option.status == "UNKNOWN"
    assert report.recommended_option_id is None
    assert report.status == "UNKNOWN"


def test_all_ineligible_is_no_eligible() -> None:
    report = compare(POWER_REQUIREMENT, [POWER_OPTIONS[0]], _profile("balanced"))
    assert report.status == "NO_ELIGIBLE"
    assert report.recommended_option_id is None
    assert report.ranking == []


def test_scores_are_bounded_and_deterministic() -> None:
    for requirement, options in CASES:
        for profile in default_profiles():
            first = compare(requirement, options, profile)
            second = compare(requirement, options, profile)
            assert first.report_sha256 == second.report_sha256
            assert first.canonical() == second.canonical()
            _assert_scores_bounded(first)


def test_three_cases_all_profiles_pass() -> None:
    for requirement, options in CASES:
        for profile in default_profiles():
            report = compare(requirement, options, profile)
            assert report.status == "PASS", (requirement.requirement_id, profile.name)
            assert report.recommended_option_id is not None
            assert report.ranking
            recommended = next(
                option for option in report.options
                if option.option_id == report.recommended_option_id
            )
            assert recommended.recommended is True
            assert recommended.status == "ELIGIBLE"


def test_report_rejects_recommended_unknown_option() -> None:
    from app.comparison import ComparisonReport, ComparisonRequirement

    requirement = ComparisonRequirement(requirement_id="x", text="x")
    with pytest.raises(Exception):
        ComparisonReport(
            requirement=requirement,
            profile=_profile("balanced"),
            status="PASS",
            recommended_option_id="missing",
        )
