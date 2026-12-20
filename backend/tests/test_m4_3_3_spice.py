"""M4.3.3 SPICE 引擎专项测试。

- 网表生成、模型来源、确定性；
- CSV 解析与四个分析器（用合成数据，不依赖 ngspice）；
- 缺数据 → UNKNOWN / VALIDATION_FAILED，不得 PASS；
- ngspice 可用时四个真实案例必须 PASS；不可用时必须 BLOCKED。
"""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from app.spice import (
    build_555_case,
    build_buck_case,
    build_opamp_case,
    build_rc_case,
    find_ngspice,
    run_all,
    run_case,
)
from app.spice.analysis import analyze_case, read_wrdata
from app.spice.models import SimulationResult


def _write_csv(path: Path, rows: list[list[float]]) -> None:
    path.write_text(
        "\n".join(" ".join(f"{value:.10e}" for value in row) for row in rows) + "\n",
        encoding="utf-8",
    )


def test_case_builders_are_deterministic_and_declare_models() -> None:
    builders = [build_555_case, build_rc_case, build_opamp_case, build_buck_case]
    for builder in builders:
        first = builder()
        second = builder()
        assert first.netlist == second.netlist
        assert first.netlist_sha256() == second.netlist_sha256()
        assert first.models
        for model in first.models:
            assert model.source_ref
            assert model.data_version
        assert first.run_parameters
        assert first.notes


def test_wrdata_parser_skips_header() -> None:
    path = Path("test_wrdata.csv")
    try:
        path.write_text(
            " time v(out) v(tim)\n"
            " 0.0 1.0 2.0\n"
            " 1.0e-3 3.0 4.0\n",
            encoding="utf-8",
        )
        rows = read_wrdata(path)
        assert rows == [[0.0, 1.0, 2.0], [0.001, 3.0, 4.0]]
    finally:
        path.unlink(missing_ok=True)


def test_555_analyzer_with_synthetic_waveform(tmp_path: Path) -> None:
    case = build_555_case()
    rows = []
    for i in range(0, 6001):
        t = i * 0.001
        phase = t % 1.0
        out = 5.0 if phase < 0.667 else 0.1
        if phase < 0.667:
            tim = 1.667 + (3.333 - 1.667) * (phase / 0.667)
        else:
            tim = 3.333 - (3.333 - 1.667) * ((phase - 0.667) / 0.333)
        rows.append([t, out, tim, 0.01 if out > 2.5 else 0.0])
    _write_csv(tmp_path / "555.csv", rows)
    measurements = {m.name: m for m in analyze_case(case, tmp_path)}
    assert measurements["frequency"].status == "PASS"
    assert measurements["frequency"].value == pytest.approx(1.0, abs=0.02)
    assert measurements["duty_cycle"].status == "PASS"
    assert measurements["led_current"].status == "PASS"


def test_rc_analyzer_with_synthetic_response(tmp_path: Path) -> None:
    case = build_rc_case()
    r, c = 10000.0, 15e-09
    fc = 1.0 / (2.0 * math.pi * r * c)
    rows = []
    for i in range(0, 401):
        f = 10.0 * (10 ** (i / 100.0))
        db = -10.0 * math.log10(1.0 + (f / fc) ** 2)
        phase = -math.atan(f / fc)
        rows.append([f, db, phase])
    _write_csv(tmp_path / "rc.csv", rows)
    measurements = {m.name: m for m in analyze_case(case, tmp_path)}
    assert measurements["cutoff_frequency"].status == "PASS"
    assert measurements["cutoff_frequency"].value == pytest.approx(fc, rel=0.02)
    assert measurements["dc_gain_db"].status == "PASS"
    assert measurements["cutoff_phase"].status == "PASS"


def test_opamp_analyzer_with_synthetic_data(tmp_path: Path) -> None:
    case = build_opamp_case()
    gain = 1.0 + 91000.0 / 10000.0
    (tmp_path / "ngspice.log").write_text(
        "No. of Data Rows : 10\nv(out) = 1.010000e+00\n", encoding="utf-8"
    )
    _write_csv(tmp_path / "opamp_ac.csv", [[1000.0, 20.0 * math.log10(gain)]])
    _write_csv(tmp_path / "opamp_tran.csv", [[0.0, 1.01], [0.002, 1.01]])
    measurements = {m.name: m for m in analyze_case(case, tmp_path)}
    assert measurements["dc_output"].status == "PASS"
    assert measurements["ac_gain"].status == "PASS"
    assert measurements["transient_output"].status == "PASS"


def test_buck_analyzer_with_synthetic_data(tmp_path: Path) -> None:
    case = build_buck_case()
    rows = []
    for i in range(0, 501):
        t = i * 1e-05
        rows.append([t, 3.2 + 0.001 * math.sin(t * 1e5), 0.48, 5.0 if (t * 500000) % 1 < 0.66 else -0.2])
    _write_csv(tmp_path / "buck.csv", rows)
    measurements = {m.name: m for m in analyze_case(case, tmp_path)}
    assert measurements["vout_mean"].status == "PASS"
    assert measurements["vout_ripple_pp"].status == "PASS"
    assert measurements["inductor_current_mean"].status == "PASS"
    assert measurements["inductor_current_peak"].status == "PASS"


def test_missing_csv_is_not_pass(tmp_path: Path) -> None:
    case = build_rc_case()
    measurements = analyze_case(case, tmp_path)
    assert measurements
    assert all(m.status == "UNKNOWN" for m in measurements)


def test_result_rejects_pass_with_failed_measurement() -> None:
    from app.spice.models import Measurement

    case = build_rc_case()
    with pytest.raises(Exception):
        SimulationResult(
            case_id=case.case_id,
            title=case.title,
            analysis=case.analysis,
            status="PASS",
            netlist_sha256=case.netlist_sha256(),
            models=case.models,
            measurements=[
                Measurement(
                    name="x", value=1.0, unit="", status="FAIL",
                    expected_min=2.0, expected_max=3.0,
                )
            ],
        )


def test_blocked_when_ngspice_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.spice.runner.find_ngspice", lambda: None)
    result = run_case(build_rc_case(), tmp_path)
    assert result.status == "BLOCKED"
    assert "ngspice" in result.failure_reason
    assert result.measurements == []


def test_real_ngspice_cases(tmp_path: Path) -> None:
    executable = find_ngspice()
    cases = [build_555_case(), build_rc_case(), build_opamp_case(), build_buck_case()]
    bundle = run_all(cases, tmp_path, executable)
    if executable is None:
        assert all(result.status == "BLOCKED" for result in bundle.results)
        assert all(result.failure_reason for result in bundle.results)
        return
    assert len(bundle.results) == 4
    for result in bundle.results:
        assert result.status == "PASS", (result.case_id, result.status, result.measurements,
                                          result.failure_reason, result.log_excerpt)
        assert result.measurements
        assert all(m.status == "PASS" for m in result.measurements)
        assert result.engine_version.startswith("ngspice")
        assert result.artifacts.get("netlist")
