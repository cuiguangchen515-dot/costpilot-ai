"""器件选型引擎：ComponentRequirement × ComponentRecord → SelectionReport。

匹配规则（全部为硬约束，除非标注 SOFT）：
- 额定电压 / 电流 / 功率必须覆盖需求；
- 工作温度范围必须覆盖需求；
- 必需引脚必须存在且名称一致；
- 封装偏好不满足 → 需要改外围/封装（DESIGN_CHANGE_REQUIRED）；
- 必要外围标志（如 fixed_output）不满足 → DESIGN_CHANGE_REQUIRED；
- 缺关键数据 → UNKNOWN；数据来源冲突 → CONFLICTED；
- 电气与引脚都满足，但 LCSC/数据未核验 → REFERENCE_ONLY（不得称为 DIRECT）。
"""
from __future__ import annotations

from typing import Iterable, Mapping

from .models import (
    CandidateSelection,
    ComponentRecord,
    ComponentRequirement,
    RejectedRecord,
    SelectionCheck,
    SelectionReport,
)

LIMITATIONS = (
    "M4.3.2 只做选型匹配，不进行真实 EDA UUID/符号/封装绑定（M4.4）。",
    "本地器件数据用于参考；LCSC 编号未核验时状态必须为 UNVERIFIED，不得称为已验证器件。",
    "额定值按 datasheet 摘要记录；最终设计必须回查原始 datasheet 与实物工况。",
)

_RATING_KEYS = {
    "voltage": ("ratings", "voltage_max"),
    "current": ("ratings", "current_max"),
    "power": ("ratings", "power_max"),
}

# 需求键 → 器件 electrical 字段（min 表示下限，max 表示上限）。
_ELECTRICAL_KEYS = {
    "gbw": "gbw",
    "rds_on": "rds_on",
    "dropout": "dropout",
    "vgs_th": "vgs_th",
    "vout": "vout",
    "iout": "iout",
    "vf": "vf",
    "hfe": "hfe",
    "fsw": "fsw",
    "output_headroom": "output_headroom",
}

_PRESTIGE = {
    "DIRECT_REPLACEMENT": 0,
    "REFERENCE_ONLY": 1,
    "DESIGN_CHANGE_REQUIRED": 2,
    "UNKNOWN": 3,
    "CONFLICTED": 4,
}


def _check(
    checks: list[SelectionCheck],
    check_id: str,
    status: str,
    detail: str,
    actual: float | str | None = None,
    limit: float | str | None = None,
    severity: str = "HARD",
) -> None:
    checks.append(
        SelectionCheck(
            check_id=check_id,
            status=status,  # type: ignore[arg-type]
            severity=severity,  # type: ignore[arg-type]
            detail=detail,
            actual=actual,
            limit=limit,
        )
    )


def _eval_limit(
    checks: list[SelectionCheck],
    limit_key: str,
    limit,
    record: ComponentRecord,
) -> tuple[bool, bool]:
    """返回 (hard_fail, unknown)。"""
    section, field = _RATING_KEYS[limit_key]
    payload: Mapping = getattr(record, section)
    datum = payload.get(field)
    if datum is None:
        if limit.required:
            _check(checks, f"{limit_key.upper()}_DATA", "UNKNOWN",
                   f"{record.record_id} 缺少 {field} 数据", None, limit.min if limit.min is not None else limit.max)
            return False, True
        return False, False
    actual = datum.value
    if isinstance(actual, str) or actual is None:
        _check(checks, f"{limit_key.upper()}_DATA", "UNKNOWN",
               f"{record.record_id} 的 {field} 不是数值")
        return False, True
    passed = True
    detail = f"{field}={actual:g}{datum.unit}"
    if limit.min is not None and actual < limit.min:
        passed = False
        detail += f" < 需求下限 {limit.min:g}"
    if limit.max is not None and actual > limit.max:
        passed = False
        detail += f" > 需求上限 {limit.max:g}"
    _check(checks, f"{limit_key.upper()}_RATING", "PASS" if passed else "FAIL", detail,
           actual, limit.min if limit.min is not None else limit.max)
    return (not passed), False


def _eval_value(
    checks: list[SelectionCheck],
    limit,
    record: ComponentRecord,
) -> tuple[bool, bool]:
    datum = record.electrical.get("value")
    if datum is None:
        if limit.required:
            _check(checks, "VALUE_DATA", "UNKNOWN", f"{record.record_id} 缺少 value 数据")
            return False, True
        return False, False
    if not isinstance(datum.value, (int, float)):
        _check(checks, "VALUE_DATA", "UNKNOWN", f"{record.record_id} 的 value 不是数值")
        return False, True
    actual = float(datum.value)
    passed = True
    detail = f"value={actual:g}{datum.unit}"
    if limit.min is not None and actual < limit.min:
        passed = False
        detail += f" < 需求下限 {limit.min:g}"
    if limit.max is not None and actual > limit.max:
        passed = False
        detail += f" > 需求上限 {limit.max:g}"
    _check(checks, "VALUE_RANGE", "PASS" if passed else "FAIL", detail,
           actual, limit.min if limit.min is not None else limit.max)
    return (not passed), False


def _eval_electrical(
    checks: list[SelectionCheck],
    key: str,
    limit,
    record: ComponentRecord,
) -> tuple[bool, bool]:
    field = _ELECTRICAL_KEYS[key]
    datum = record.electrical.get(field)
    if datum is None:
        if limit.required:
            _check(checks, f"{key.upper()}_DATA", "UNKNOWN",
                   f"{record.record_id} 缺少 {field} 数据")
            return False, True
        return False, False
    if not isinstance(datum.value, (int, float)):
        _check(checks, f"{key.upper()}_DATA", "UNKNOWN", f"{field} 不是数值")
        return False, True
    actual = float(datum.value)
    passed = True
    detail = f"{field}={actual:g}{datum.unit}"
    if limit.min is not None and actual < limit.min:
        passed = False
        detail += f" < 需求下限 {limit.min:g}"
    if limit.max is not None and actual > limit.max:
        passed = False
        detail += f" > 需求上限 {limit.max:g}"
    _check(checks, f"{key.upper()}_VALUE", "PASS" if passed else "FAIL", detail,
           actual, limit.min if limit.min is not None else limit.max)
    return (not passed), False


def _eval_record(
    requirement: ComponentRequirement,
    record: ComponentRecord,
) -> tuple[CandidateSelection | None, RejectedRecord | None]:
    checks: list[SelectionCheck] = []
    reasons: list[str] = []

    if record.kind != requirement.role:
        return None, RejectedRecord(
            record_id=record.record_id,
            mpn=record.mpn,
            reasons=[f"角色不匹配：需要 {requirement.role}，实际 {record.kind}"],
        )
    if record.trust_state == "CONFLICTED":
        return (
            CandidateSelection(
                record_id=record.record_id,
                mpn=record.mpn,
                manufacturer=record.manufacturer,
                lcsc=record.lcsc,
                lcsc_status=record.lcsc_status,
                package=record.package,
                data_trust=record.trust_state,
                status="CONFLICTED",
                checks=checks,
                reasons=["器件数据来源相互冲突（trust_state=CONFLICTED）"],
            ),
            None,
        )

    unknown = False
    design_change = False
    hard_fail = False

    for key, limit in requirement.limits.items():
        if key in _RATING_KEYS:
            fail, missing = _eval_limit(checks, key, limit, record)
            hard_fail = hard_fail or fail
            unknown = unknown or missing
        elif key == "value":
            fail, missing = _eval_value(checks, limit, record)
            hard_fail = hard_fail or fail
            unknown = unknown or missing
        elif key in _ELECTRICAL_KEYS:
            fail, missing = _eval_electrical(checks, key, limit, record)
            hard_fail = hard_fail or fail
            unknown = unknown or missing
        elif key in ("temp_min", "temp_max"):
            continue
        else:
            _check(checks, f"LIMIT_{key.upper()}_UNSUPPORTED", "UNKNOWN",
                   f"选型引擎不识别约束 {key}")
            unknown = True

    temp_min = requirement.limits.get("temp_min")
    if temp_min is not None and temp_min.min is not None:
        passed = record.operating_temp_c.min_c <= temp_min.min
        _check(checks, "TEMP_MIN", "PASS" if passed else "FAIL",
               f"器件最低温度 {record.operating_temp_c.min_c:g}°C vs 需求 {temp_min.min:g}°C",
               record.operating_temp_c.min_c, temp_min.min)
        hard_fail = hard_fail or not passed
    temp_max = requirement.limits.get("temp_max")
    if temp_max is not None and temp_max.max is not None:
        passed = record.operating_temp_c.max_c >= temp_max.max
        _check(checks, "TEMP_MAX", "PASS" if passed else "FAIL",
               f"器件最高温度 {record.operating_temp_c.max_c:g}°C vs 需求 {temp_max.max:g}°C",
               record.operating_temp_c.max_c, temp_max.max)
        hard_fail = hard_fail or not passed

    for pin in requirement.required_pins:
        if pin.pin not in record.pins:
            _check(checks, f"PIN_{pin.pin}_MISSING", "UNKNOWN",
                   f"器件引脚表中缺少 {pin.pin}")
            unknown = True
        elif record.pins[pin.pin] != pin.name:
            _check(checks, f"PIN_{pin.pin}_NAME", "FAIL",
                   f"引脚 {pin.pin} 名称为 {record.pins[pin.pin]!r}，需求 {pin.name!r}",
                   record.pins[pin.pin], pin.name)
            design_change = True

    if requirement.preferred_packages and record.package not in requirement.preferred_packages:
        _check(checks, "PACKAGE_PREFERENCE", "FAIL",
               f"封装 {record.package!r} 不在偏好列表 {requirement.preferred_packages}",
               record.package, "|".join(requirement.preferred_packages), "SOFT")
        design_change = True

    for flag, expected in requirement.required_flags.items():
        actual = record.peripheral.get(flag)
        if actual is None:
            _check(checks, f"FLAG_{flag}_DATA", "UNKNOWN", f"器件未声明外围标志 {flag}")
            unknown = True
        elif actual != expected:
            _check(checks, f"FLAG_{flag}", "FAIL",
                   f"{flag}={actual}，需求 {expected}", actual, expected)
            design_change = True
        else:
            _check(checks, f"FLAG_{flag}", "PASS", f"{flag}={actual}", actual, expected)

    if hard_fail:
        reasons = [
            f"{c.check_id}: {c.detail}" for c in checks if c.status == "FAIL" and c.severity == "HARD"
        ]
        return None, RejectedRecord(record_id=record.record_id, mpn=record.mpn, reasons=reasons)

    if unknown:
        status = "UNKNOWN"
        reasons = [f"{c.check_id}: {c.detail}" for c in checks if c.status == "UNKNOWN"]
    elif design_change:
        status = "DESIGN_CHANGE_REQUIRED"
        reasons = [f"{c.check_id}: {c.detail}" for c in checks if c.status == "FAIL"]
    elif record.trust_state != "VERIFIED" or record.lcsc_status != "VERIFIED":
        status = "REFERENCE_ONLY"
        reasons = [
            f"数据可信状态 {record.trust_state} / LCSC {record.lcsc_status}；"
            "只能作为参考，M4.4 必须重新绑定真实库器件"
        ]
    else:
        status = "DIRECT_REPLACEMENT"
        reasons = ["电气、温度、引脚、封装与外围标志全部满足"]

    return (
        CandidateSelection(
            record_id=record.record_id,
            mpn=record.mpn,
            manufacturer=record.manufacturer,
            lcsc=record.lcsc,
            lcsc_status=record.lcsc_status,
            package=record.package,
            data_trust=record.trust_state,
            status=status,  # type: ignore[arg-type]
            checks=checks,
            reasons=reasons,
        ),
        None,
    )


def evaluate(
    requirement: ComponentRequirement,
    records: Iterable[ComponentRecord],
) -> SelectionReport:
    candidates: list[CandidateSelection] = []
    rejected: list[RejectedRecord] = []
    for record in sorted(records, key=lambda r: r.record_id):
        if record.kind != requirement.role:
            continue
        candidate, rejection = _eval_record(requirement, record)
        if candidate is not None:
            candidates.append(candidate)
        if rejection is not None:
            rejected.append(rejection)

    candidates.sort(key=lambda c: (_PRESTIGE[c.status], c.record_id))
    selected = candidates[0] if candidates else None
    unknowns = sorted(
        {
            check.check_id
            for candidate in candidates
            for check in candidate.checks
            if check.status == "UNKNOWN"
        }
    )

    if selected is None:
        if any(c.status == "CONFLICTED" for c in candidates):
            status = "CONFLICTED"
        elif candidates:
            status = "UNKNOWN"
        else:
            status = "NEEDS_INPUT"
    elif selected.status == "CONFLICTED":
        status = "CONFLICTED"
    elif selected.status == "UNKNOWN":
        status = "UNKNOWN"
    elif selected.status == "DESIGN_CHANGE_REQUIRED":
        status = "DESIGN_CHANGE_REQUIRED"
    else:
        status = "PASS"

    report = SelectionReport(
        requirement=requirement,
        status=status,  # type: ignore[arg-type]
        candidates=candidates,
        rejected=rejected,
        selected_record_id=selected.record_id if selected else None,
        unknowns=unknowns,
        limitations=list(LIMITATIONS),
    )
    return report.finalized()


def select(
    requirement: ComponentRequirement,
    records: Iterable[ComponentRecord],
) -> SelectionReport:
    return evaluate(requirement, records)


__all__ = ["LIMITATIONS", "evaluate", "select"]
