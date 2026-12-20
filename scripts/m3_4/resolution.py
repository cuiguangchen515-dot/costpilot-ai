"""S1/S2 参数解析：显式值、默认值、缺失项与 assumption_record。

纪律（design 5.1–5.4 / C1）：
  - 每个值必须标记 EXPLICIT / DEFAULT_WITH_EVIDENCE / UNRESOLVED；
  - C1 的 DC bias、温度曲线、有效容量在库快照中无数据时必须是 UNKNOWN；
  - UNKNOWN 不得写成 PASS；
  - S1 只处理需求级参数；有效容量属于 S2，按 E1 允许继续连通性验证，
    但整体终态保持 NEEDS_INPUT。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

EXPLICIT = "EXPLICIT"
DEFAULT = "DEFAULT_WITH_EVIDENCE"
UNRESOLVED = "UNRESOLVED"
PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"

E2E_LOW_HZ = 0.8
E2E_HIGH_HZ = 1.2
DUTY_LOW, DUTY_HIGH = 40.0, 60.0
LED_CURRENT_LOW_MA, LED_CURRENT_HIGH_MA = 4.0, 10.0
LED_CURRENT_ABS_MAX_MA = 20.0


def _num(text: str) -> float | None:
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", text or "")
    return float(m.group(1)) if m else None


def _record(
    parameter: str,
    level: str,
    value: Any,
    reason: str,
    source: str,
    impact: str,
    verification: str,
    *,
    stage: str,
    critical: bool,
) -> dict[str, Any]:
    return {
        "parameter": parameter,
        "level": level,
        "value": value,
        "reason": reason,
        "source": source,
        "impact": impact,
        "verification": verification,
        "stage": stage,
        "critical": critical,
    }


def _stage_status(records: list[dict[str, Any]], stage: str) -> str:
    rows = [r for r in records if r["stage"] == stage]
    if any(r["critical"] and r["verification"] == FAIL for r in rows):
        return FAIL
    if any(r["critical"] and r["verification"] == UNKNOWN for r in rows):
        return UNKNOWN
    return PASS


def _capability_keys(properties: dict[str, str]) -> dict[str, list[str]]:
    finding: dict[str, list[str]] = {"dc_bias": [], "temp_curve": [], "effective": []}
    for key in properties:
        low = key.lower()
        if "dc" in low and "bias" in low:
            finding["dc_bias"].append(key)
        if "curve" in low and ("temp" in low or "bias" in low):
            finding["temp_curve"].append(key)
        if "effective" in low or ("cap" in low and ("@" in low or "vs" in low)):
            finding["effective"].append(key)
    return finding


def _capacitor_records(component, catalog, v_work_max: float, required_rated: float) -> list[dict[str, Any]]:
    dev = next((d for d in catalog.devices if d.device_uuid == component.library.device_uuid), None)
    if dev is None:
        return [
            _record(
                f"capacitor.{component.refdes.lower()}.identity", UNRESOLVED, component.library.device_uuid,
                "device UUID not found in frozen catalog", "catalog", "cannot assess capacitor",
                UNKNOWN, stage="S2", critical=True,
            )
        ]
    props = dev.properties
    ref = component.refdes
    low = ref.lower()
    rating = _num(props.get("Voltage Rating", component.parameters.voltage_rating))
    tolerance = props.get("Tolerance", component.parameters.tolerance)
    dielectric = props.get("Temperature Coefficient", "")
    caps = _capability_keys(props)
    rows: list[dict[str, Any]] = []

    rated_ok = rating is not None and rating >= required_rated
    rows.append(
        _record(
            f"capacitor.{low}.voltage_rating", DEFAULT,
            f"{rating:g} V" if rating is not None else "UNKNOWN",
            f"V_rated >= 2 x V_work_max ({required_rated:g} V); this is a screening rule only",
            f"catalog:{dev.name}.properties.Voltage Rating",
            "rated voltage sufficient for screening" if rated_ok else "rated voltage insufficient",
            PASS if rated_ok else FAIL, stage="S2", critical=True,
        )
    )
    rows.append(
        _record(
            f"capacitor.{low}.dielectric", DEFAULT, dielectric or "UNKNOWN",
            "dielectric class from library property", f"catalog:{dev.name}.properties.Temperature Coefficient",
            "X5R/X7R noted; does not by itself prove effective capacitance",
            PASS if dielectric else UNKNOWN, stage="S2", critical=False,
        )
    )
    rows.append(
        _record(
            f"capacitor.{low}.tolerance", DEFAULT, tolerance or "UNKNOWN",
            "tolerance from library property", f"catalog:{dev.name}.properties.Tolerance",
            "nominal tolerance only; not a bias/temperature derating",
            PASS if tolerance else UNKNOWN, stage="S2", critical=False,
        )
    )

    if caps["dc_bias"]:
        key = caps["dc_bias"][0]
        rows.append(
            _record(
                f"capacitor.{low}.dc_bias", DEFAULT, props[key],
                f"library property {key}", f"catalog:{dev.name}.properties.{key}",
                "used for effective capacitance assessment", PASS, stage="S2", critical=False,
            )
        )
    else:
        rows.append(
            _record(
                f"capacitor.{low}.dc_bias", UNRESOLVED, "UNKNOWN",
                "frozen library snapshot has no DC bias curve/table", f"catalog:{dev.name}",
                "cannot derive capacitance loss under 5V bias", UNKNOWN, stage="S2", critical=False,
            )
        )

    if caps["temp_curve"]:
        key = caps["temp_curve"][0]
        rows.append(
            _record(
                f"capacitor.{low}.temperature_characteristic", DEFAULT, props[key],
                f"library property {key}", f"catalog:{dev.name}.properties.{key}",
                "used for effective capacitance assessment", PASS, stage="S2", critical=False,
            )
        )
    else:
        rows.append(
            _record(
                f"capacitor.{low}.temperature_characteristic", UNRESOLVED, "UNKNOWN",
                "library snapshot has dielectric class but no capacitance-vs-temperature data",
                f"catalog:{dev.name}", "cannot derive capacitance change over -20..70 C",
                UNKNOWN, stage="S2", critical=False,
            )
        )

    if caps["effective"]:
        key = caps["effective"][0]
        rows.append(
            _record(
                f"capacitor.{low}.effective_capacitance", DEFAULT, props[key],
                f"library property {key}", f"catalog:{dev.name}.properties.{key}",
                "recompute timing with effective capacitance", PASS, stage="S2", critical=(ref == "C1"),
            )
        )
    else:
        rows.append(
            _record(
                f"capacitor.{low}.effective_capacitance", UNRESOLVED, "UNKNOWN",
                "no DC bias / temperature / effective-capacitance data in frozen library snapshot",
                f"catalog:{dev.name}",
                "nominal 10uF remains provisional; timing under real bias/temperature cannot be verified",
                UNKNOWN, stage="S2", critical=(ref == "C1"),
            )
        )
    return rows


def build(
    requirement,
    component_plan,
    catalog,
    *,
    mode: str = "batch",
    interactive_answers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    for ev in requirement.extraction:
        parameter = f"requirement.{ev.field}"
        if parameter in seen:
            continue
        seen.add(parameter)
        level = DEFAULT if ev.rule.startswith("default:") else EXPLICIT
        records.append(
            _record(
                parameter, level, ev.value,
                f"rule={ev.rule}" + (f"; matched={ev.matched_text}" if ev.matched_text else ""),
                "requirement.extraction", "", PASS, stage="S1",
                critical=ev.field in ("supply.voltage_v", "acceptance.frequency"),
            )
        )

    records.append(
        _record(
            "requirement.assumptions", DEFAULT, requirement.assumptions,
            "structured requirement assumptions", "requirement.assumptions",
            "all defaults are auditable", PASS, stage="S1", critical=False,
        )
    )
    records.append(
        _record(
            "constraint.real_parts_only", EXPLICIT, requirement.constraints.real_parts_only,
            "input requires real purchasable parts", "requirement.constraints.real_parts_only",
            "selection must bind real EDA library devices", PASS, stage="S1",
            critical=True,
        )
    )

    analysis = component_plan.analysis
    band_low = round(analysis.target_frequency_hz * 0.8, 6)
    band_high = round(analysis.target_frequency_hz * 1.2, 6)
    freq_ok = band_low <= analysis.computed_frequency_hz <= band_high
    records.append(
        _record(
            "acceptance.frequency_band_m3_4", DEFAULT, f"{band_low:g}-{band_high:g} Hz",
            "'about 1Hz' -> target +/-20% (design 5.2); M3.1 raw band 0.5-2Hz also reported",
            "docs/eda_m3_4_design.md#5.2",
            f"computed nominal frequency {analysis.computed_frequency_hz:g} Hz",
            PASS if freq_ok else FAIL, stage="S1", critical=True,
        )
    )
    duty_ok = DUTY_LOW <= analysis.computed_duty_pct <= DUTY_HIGH
    records.append(
        _record(
            "acceptance.duty", DEFAULT, f"{DUTY_LOW:g}-{DUTY_HIGH:g} %",
            "555 astable typical duty range", "docs/eda_m3_4_design.md#5.2",
            f"computed duty {analysis.computed_duty_pct:g} %",
            PASS if duty_ok else FAIL, stage="S1", critical=True,
        )
    )
    led_ok = (
        LED_CURRENT_LOW_MA <= analysis.led_current_min_ma
        and analysis.led_current_max_ma <= min(LED_CURRENT_HIGH_MA, LED_CURRENT_ABS_MAX_MA)
    )
    records.append(
        _record(
            "acceptance.led_current", DEFAULT,
            f"{analysis.led_current_min_ma:g}-{analysis.led_current_max_ma:g} mA",
            "library LED rated 20mA; design target 4-10mA", "catalog LED_RED_0603 + design 5.2",
            "R3 selection must keep current inside range", PASS if led_ok else FAIL,
            stage="S1", critical=True,
        )
    )

    v_work_max = requirement.supply.voltage_v * (1 + requirement.supply.tolerance_pct / 100.0)
    required_rated = 2.0 * v_work_max
    records.append(
        _record(
            "supply.v_work_max", DEFAULT, f"{v_work_max:g} V",
            "5V nominal x (1 + 5% tolerance)", "requirement.supply",
            f"capacitor screening threshold {required_rated:g} V", PASS,
            stage="S2", critical=False,
        )
    )

    for comp in component_plan.components:
        dev = next((d for d in catalog.devices if d.device_uuid == comp.library.device_uuid), None)
        records.append(
            _record(
                f"component.{comp.refdes.lower()}.identity", DEFAULT,
                {
                    "device_uuid": comp.library.device_uuid,
                    "symbol_uuid": comp.library.symbol_uuid,
                    "footprint_uuid": comp.library.footprint_uuid,
                    "supplier_part": comp.supplier_part,
                    "library_name": dev.name if dev else None,
                },
                "ComponentPlan bound to frozen EDA library snapshot",
                "backend/app/planning/catalog/eda_library_snapshot.json",
                "placement must use the same device UUID", PASS,
                stage="S2", critical=comp.refdes in ("U1", "LED1"),
            )
        )
        if comp.role == "capacitor":
            records.extend(_capacitor_records(comp, catalog, v_work_max, required_rated))

    records.append(
        _record(
            "design.timing.frequency_nominal", DEFAULT, f"{analysis.computed_frequency_hz:g} Hz",
            "f=1.44/((R1+2R2)C1) using nominal 10uF C1; effective capacitance is UNKNOWN",
            "ComponentPlan.analysis",
            "nominal value only; not proof under DC bias/temperature",
            PASS if freq_ok else FAIL, stage="S2", critical=True,
        )
    )
    records.append(
        _record(
            "design.led_current_nominal", DEFAULT,
            f"{analysis.led_current_min_ma:g}-{analysis.led_current_max_ma:g} mA",
            "VOH/Vf/R3 estimate from library properties", "ComponentPlan.analysis",
            "nominal current inside acceptance range", PASS if led_ok else FAIL,
            stage="S2", critical=True,
        )
    )

    s1_status = _stage_status(records, "S1")
    s2_status = _stage_status(records, "S2")
    critical_unknown = [
        r["parameter"] for r in records if r["critical"] and r["verification"] == UNKNOWN
    ]
    critical_failed = [
        r["parameter"] for r in records if r["critical"] and r["verification"] == FAIL
    ]
    summary = {
        "records": len(records),
        "explicit": sum(1 for r in records if r["level"] == EXPLICIT),
        "defaultWithEvidence": sum(1 for r in records if r["level"] == DEFAULT),
        "unresolved": sum(1 for r in records if r["level"] == UNRESOLVED),
        "verificationPass": sum(1 for r in records if r["verification"] == PASS),
        "verificationUnknown": sum(1 for r in records if r["verification"] == UNKNOWN),
        "verificationFail": sum(1 for r in records if r["verification"] == FAIL),
    }
    return {
        "schema": "AssumptionRecord.v1",
        "mode": mode,
        "interactiveAnswers": interactive_answers or [],
        "records": records,
        "summary": summary,
        "stages": {"S1": s1_status, "S2": s2_status},
        "criticalUnknown": critical_unknown,
        "criticalFailed": critical_failed,
        "status": UNKNOWN if critical_unknown else (FAIL if critical_failed else PASS),
        "computed": {
            "frequency_hz": analysis.computed_frequency_hz,
            "frequency_band_hz": [band_low, band_high],
            "frequency_in_band": freq_ok,
            "duty_pct": analysis.computed_duty_pct,
            "duty_in_range": duty_ok,
            "led_current_ma": [analysis.led_current_min_ma, analysis.led_current_max_ma],
            "led_current_in_range": led_ok,
            "v_work_max_v": v_work_max,
            "required_capacitor_rating_v": required_rated,
        },
    }


__all__ = ["DEFAULT", "EXPLICIT", "FAIL", "PASS", "UNKNOWN", "UNRESOLVED", "build"]
