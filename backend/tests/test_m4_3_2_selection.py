"""M4.3.2 器件选型引擎专项测试。

覆盖：真实参考数据一致性、五态匹配、硬约束拒绝、外围变更、数据不足、
数据冲突、引脚/温度负向、确定性与哈希。
"""
from __future__ import annotations

import pytest

from app.selection import (
    ComponentRecord,
    ComponentRequirement,
    Limit,
    ParamDatum,
    PinRequirement,
    TemperatureRange,
    evaluate,
    load_records,
)


def _datum(value, unit, source="test:datasheet", version="test-v1"):
    return ParamDatum(value=value, unit=unit, source_ref=source, data_version=version)


def _record(**overrides) -> ComponentRecord:
    base = dict(
        record_id="test.part",
        kind="resistor",
        manufacturer="TestCo",
        mpn="TEST-1K",
        lcsc=None,
        lcsc_status="UNVERIFIED",
        package="0603",
        pin_count=2,
        pins={"1": "P1", "2": "P2"},
        ratings={
            "voltage_max": _datum(75.0, "V"),
            "current_max": _datum(0.1, "A"),
            "power_max": _datum(0.1, "W"),
        },
        electrical={"value": _datum(1000.0, "ohm")},
        operating_temp_c=TemperatureRange(min_c=-55.0, max_c=155.0),
        peripheral={},
        datasheet_ref="test datasheet",
        data_version="test-v1",
        trust_state="REFERENCE_ONLY",
        notes=[],
    )
    base.update(overrides)
    return ComponentRecord(**base)


def _req(role: str = "resistor", **kwargs) -> ComponentRequirement:
    return ComponentRequirement(requirement_id="req", role=role, **kwargs)


def test_real_dataset_is_consistent() -> None:
    records = load_records()
    assert len(records) >= 20
    ids = [r.record_id for r in records]
    assert len(ids) == len(set(ids))
    for record in records:
        assert record.pin_count == len(record.pins)
        assert record.data_version
        assert record.datasheet_ref
        if record.lcsc_status == "VERIFIED":
            assert record.lcsc
        # 本地数据没有经过真实库核验，不允许出现 VERIFIED 器件。
        assert record.trust_state != "VERIFIED"


def test_555_timer_selection_is_reference_only() -> None:
    requirement = _req(
        role="timer",
        limits={"voltage": Limit(min=4.5, max=16.0, unit="V")},
        preferred_packages=["SOIC-8"],
        required_pins=[
            PinRequirement(pin="1", name="GND"),
            PinRequirement(pin="8", name="VCC"),
            PinRequirement(pin="7", name="DISCH"),
        ],
    )
    report = evaluate(requirement, load_records())
    assert report.status == "PASS"
    assert report.selected_record_id == "ti.ne555dr"
    selected = report.candidates[0]
    assert selected.status == "REFERENCE_ONLY"
    assert selected.data_trust == "REFERENCE_ONLY"
    assert selected.lcsc_status == "UNVERIFIED"


def test_over_voltage_timer_has_no_candidate() -> None:
    requirement = _req(role="timer", limits={"voltage": Limit(min=20.0, unit="V")})
    report = evaluate(requirement, load_records())
    assert report.status == "NEEDS_INPUT"
    assert report.selected_record_id is None
    assert report.rejected


def test_fixed_output_buck_needs_design_change() -> None:
    requirement = _req(
        role="buck_ic",
        limits={"voltage": Limit(min=5.25, unit="V"), "current": Limit(min=0.5, unit="A")},
        required_flags={"fixed_output": True},
    )
    report = evaluate(requirement, load_records())
    assert report.status == "DESIGN_CHANGE_REQUIRED"
    assert report.selected_record_id == "mps.mp1584en"
    assert any("fixed_output" in reason for reason in report.candidates[0].reasons)


def test_opamp_headroom_rejects_lm358() -> None:
    requirement = _req(
        role="opamp",
        limits={
            "voltage": Limit(min=5.0, unit="V"),
            "gbw": Limit(min=1000000.0, unit="Hz"),
            "output_headroom": Limit(max=0.5, unit="V"),
        },
    )
    report = evaluate(requirement, load_records())
    assert report.status == "PASS"
    assert report.selected_record_id == "ti.tlv9061dbvr"
    rejected = {item.record_id for item in report.rejected}
    assert "ti.lm358dr" in rejected


def test_ldo_fixed_output_selection() -> None:
    requirement = _req(
        role="ldo",
        limits={
            "voltage": Limit(min=5.0, max=15.0, unit="V"),
            "current": Limit(min=0.5, unit="A"),
            "vout": Limit(min=3.2, max=3.4, unit="V"),
            "dropout": Limit(max=1.5, unit="V"),
        },
        required_flags={"fixed_output": True},
    )
    report = evaluate(requirement, load_records())
    assert report.status == "PASS"
    assert report.selected_record_id == "ams.ams1117_3v3"
    assert report.candidates[0].status == "REFERENCE_ONLY"


def test_mosfet_selection() -> None:
    requirement = _req(
        role="mosfet_n",
        limits={
            "voltage": Limit(min=12.0, unit="V"),
            "current": Limit(min=0.5, unit="A"),
            "rds_on": Limit(max=0.05, unit="ohm"),
            "vgs_th": Limit(max=2.0, unit="V"),
        },
    )
    report = evaluate(requirement, load_records())
    assert report.status == "PASS"
    assert report.selected_record_id == "aos.ao3400a"


def test_diode_current_rejects_1n4148() -> None:
    requirement = _req(
        role="diode",
        limits={"voltage": Limit(min=12.0, unit="V"), "current": Limit(min=0.5, unit="A")},
    )
    report = evaluate(requirement, load_records())
    assert report.status == "PASS"
    assert report.selected_record_id == "diodes.1n5819w"
    assert "diodes.1n4148w" in {item.record_id for item in report.rejected}


def test_exact_resistor_value() -> None:
    requirement = _req(
        role="resistor",
        limits={"value": Limit(min=67000.0, max=69000.0, unit="ohm")},
    )
    report = evaluate(requirement, load_records())
    assert report.status == "PASS"
    assert report.selected_record_id == "yageo.rc0603fr_0768kl"


def test_missing_capacitor_value_is_needs_input() -> None:
    requirement = _req(
        role="capacitor",
        limits={"value": Limit(min=6.0e-6, max=8.0e-6, unit="F")},
    )
    report = evaluate(requirement, load_records())
    assert report.status == "NEEDS_INPUT"
    assert report.selected_record_id is None


def test_verified_record_is_direct_replacement() -> None:
    record = _record(
        record_id="test.verified",
        lcsc="C12345",
        lcsc_status="VERIFIED",
        trust_state="VERIFIED",
    )
    report = evaluate(_req(), [record])
    assert report.status == "PASS"
    assert report.candidates[0].status == "DIRECT_REPLACEMENT"


def test_missing_rating_is_unknown() -> None:
    record = _record(ratings={})
    requirement = _req(limits={"voltage": Limit(min=5.0, unit="V")})
    report = evaluate(requirement, [record])
    assert report.status == "UNKNOWN"
    assert report.candidates[0].status == "UNKNOWN"
    assert any("UNKNOWN" == check.status for check in report.candidates[0].checks)


def test_conflicted_record_is_conflicted() -> None:
    record = _record(trust_state="CONFLICTED")
    report = evaluate(_req(), [record])
    assert report.status == "CONFLICTED"
    assert report.candidates[0].status == "CONFLICTED"


def test_pin_name_mismatch_needs_design_change() -> None:
    requirement = _req(required_pins=[PinRequirement(pin="1", name="ANODE")])
    report = evaluate(requirement, [_record()])
    assert report.status == "DESIGN_CHANGE_REQUIRED"
    assert report.candidates[0].status == "DESIGN_CHANGE_REQUIRED"


def test_temperature_violation_is_rejected() -> None:
    requirement = _req(limits={"temp_max": Limit(max=200.0, unit="°C")})
    report = evaluate(requirement, [_record()])
    assert report.status == "NEEDS_INPUT"
    assert report.rejected


def test_selection_is_deterministic() -> None:
    requirement = _req(
        role="timer",
        limits={"voltage": Limit(min=4.5, max=16.0, unit="V")},
    )
    first = evaluate(requirement, load_records())
    second = evaluate(requirement, load_records())
    assert first.report_sha256 == second.report_sha256
    assert first.canonical() == second.canonical()
    assert len(first.report_sha256) == 64


def test_report_rejects_selected_not_in_candidates() -> None:
    requirement = _req()
    with pytest.raises(Exception):
        from app.selection import SelectionReport

        SelectionReport(
            requirement=requirement,
            status="PASS",
            selected_record_id="missing",
        )
