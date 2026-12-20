"""M4.1 确定性规则解析器：自然语言 → Requirement IR v2。

- 不调用 LLM，同一输入在同一 rule_set_version 下产出同一 IR；
- 只做需求理解，不选型、不生成 NetlistPlan、不执行 EDA；
- 拓扑分类与参数缺失分离；
- R6 等模糊输入不得自动归类为 555。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from .lint import require_paths
from .schema import (
    RULE_SET_VERSION,
    Assumption,
    Candidate,
    Derivation,
    Evidence,
    FieldValue,
    InputInfo,
    Intent,
    MissingItem,
    RequirementIR,
    Statuses,
    TopologyInfo,
    UnsupportedInfo,
)
from .span import SPAN_BASIS, SpanMatch, find_span, utf8_byte_span
from .topology import TOPOLOGY_FAMILIES, missing_planning_groups, priority_for

UNKNOWN_REASON = "NOT_PROVIDED"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _satisfied(fields: dict[str, FieldValue], path: str) -> bool:
    item = fields.get(path)
    return item is not None and item.value_status not in ("UNKNOWN", "NOT_APPLICABLE")


@dataclass
class _Match:
    value: Any
    span: SpanMatch
    unit: str | None = None
    operator: str = "EQUALS"


class IRBuilder:
    def __init__(self, text: str, *, family: str | None, function: str, terms: list[str]):
        self.text = text
        self.family = family
        self.function = function
        self.terms = terms
        self.fields: dict[str, FieldValue] = {}
        self.evidence: list[Evidence] = []
        self.assumptions: list[Assumption] = []
        self.derivations: list[Derivation] = []
        self.missing: list[MissingItem] = []
        self.derived_device_constraints: dict[str, Any] = {}
        self._ev_seq = 0
        self._as_seq = 0

    # ------------------------------------------------------------ 基础组件
    def _next_ev(self) -> str:
        self._ev_seq += 1
        return f"ev-{self._ev_seq:04d}"

    def _next_assumption(self) -> str:
        self._as_seq += 1
        return f"as-{self._as_seq:04d}"

    def _evidence(self, path: str, span: SpanMatch, rule_id: str) -> Evidence:
        matched = self.text[span.start : span.end]
        if matched != span.text:
            raise ValueError(f"span text mismatch for {path}: {matched!r} != {span.text!r}")
        evidence = Evidence(
            evidence_id=self._next_ev(),
            path=path,
            span=(span.start, span.end),
            utf8_byte_span=tuple(utf8_byte_span(self.text, span.start, span.end)),
            matched_text=matched,
            rule_id=rule_id,
        )
        self.evidence.append(evidence)
        return evidence

    def _priority(self, path: str) -> str:
        return priority_for(self.family, path)

    def explicit(
        self,
        path: str,
        value: Any,
        span: SpanMatch,
        rule_id: str,
        *,
        unit: str | None = None,
        operator: str = "EQUALS",
        priority: str | None = None,
    ) -> FieldValue:
        evidence = self._evidence(path, span, rule_id)
        item = FieldValue(
            path=path,
            value=value,
            unit=unit,
            operator=operator,
            value_status="EXPLICIT",
            source_type="USER_TEXT",
            priority=priority or self._priority(path),
            evidence_ids=[evidence.evidence_id],
        )
        self.fields[path] = item
        return item

    def derived(
        self,
        path: str,
        value: Any,
        rule_id: str,
        input_evidence_ids: list[str],
        *,
        unit: str | None = None,
        operator: str = "EQUALS",
        priority: str | None = None,
    ) -> FieldValue:
        derivation = Derivation(
            derivation_rule_id=rule_id,
            path=path,
            input_evidence_ids=input_evidence_ids,
            note=f"derived by {rule_id}",
        )
        self.derivations.append(derivation)
        item = FieldValue(
            path=path,
            value=value,
            unit=unit,
            operator=operator,
            value_status="DERIVED",
            source_type="DERIVED",
            priority=priority or self._priority(path),
            evidence_ids=list(input_evidence_ids),
            derivation_rule_id=rule_id,
            derivation_input_evidence_ids=list(input_evidence_ids),
        )
        self.fields[path] = item
        return item

    def assumed(
        self,
        path: str,
        value: Any,
        basis: str,
        *,
        unit: str | None = None,
        operator: str = "EQUALS",
        priority: str | None = None,
    ) -> FieldValue:
        assumption_id = self._next_assumption()
        self.assumptions.append(
            Assumption(assumption_id=assumption_id, path=path, basis=basis, value=value)
        )
        item = FieldValue(
            path=path,
            value=value,
            unit=unit,
            operator=operator,
            value_status="ASSUMED",
            source_type="DEFAULT_WITH_EVIDENCE",
            priority=priority or self._priority(path),
            assumption_id=assumption_id,
            assumption_basis=basis,
        )
        self.fields[path] = item
        return item

    def unknown(
        self, path: str, reason: str = UNKNOWN_REASON, priority: str | None = None
    ) -> FieldValue:
        item = FieldValue(
            path=path,
            value=None,
            value_status="UNKNOWN",
            source_type="NOT_PROVIDED",
            priority=priority or self._priority(path),
            unknown_reason=reason,
        )
        self.fields[path] = item
        return item

    def add_missing(self, path: str, level: str, reason: str = "NOT_PROVIDED") -> None:
        if any(item.path == path and item.level == level for item in self.missing):
            return
        self.missing.append(MissingItem(path=path, level=level, reason=reason))

    def mark_missing_unknown(self, level: str = "planning_required") -> None:
        """把缺失的正式路径同时表示为 UNKNOWN 字段（拓扑选择除外）。"""
        for item in list(self.missing):
            if item.path in self.fields or item.level == "topology_choice":
                continue
            priority = "optional" if item.level == "optional" else "planning_required"
            self.unknown(item.path, "NOT_PROVIDED", priority=priority)

    def build(
        self,
        *,
        classification_status: str,
        parameter_status: str,
        overall_status: str,
        candidates: list[Candidate] | None = None,
        device_hint: str | None = None,
        implementation_hint: str | None = None,
        confirmation_required: bool = False,
        unsupported: UnsupportedInfo | None = None,
    ) -> RequirementIR:
        require_paths(list(self.fields), allow_meta=False)
        require_paths([item.path for item in self.missing], allow_meta=True)
        return RequirementIR(
            rule_set_version=RULE_SET_VERSION,
            input=InputInfo(
                text_sha256=_sha256_text(self.text), code_point_count=len(self.text)
            ),
            intent=Intent(function=self.function, terms=list(self.terms)),
            topology=TopologyInfo(
                family=self.family,
                classification_status=classification_status,
                candidates=candidates or [],
                device_hint=device_hint,
                implementation_hint=implementation_hint,
                topology_confirmation_required=confirmation_required,
            ),
            design_requirements=self.fields,
            derived_device_constraints=self.derived_device_constraints,
            missing=self.missing,
            evidence=self.evidence,
            assumptions=self.assumptions,
            derivations=self.derivations,
            status=Statuses(
                classification_status=classification_status,
                parameter_status=parameter_status,
                overall_status=overall_status,
                selection_status="NOT_STARTED",
            ),
            unsupported=unsupported,
        )


# --------------------------------------------------------------------- 抽取
_VOLTAGE_RE = re.compile(r"(?<![A-Za-z0-9.])([0-9]+(?:\.[0-9]+)?)\s*(?:V|伏)(?![A-Za-z])")
_FREQ_RE = re.compile(r"(?<![A-Za-z0-9.])([0-9]+(?:\.[0-9]+)?)\s*(MHz|kHz|Hz)")
_MA_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*mA")
_A_RE = re.compile(r"(?<![A-Za-z0-9.])([0-9]+(?:\.[0-9]+)?)\s*A(?![A-Za-z])")
_RANGE_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*V?\s*(?:到|至|~|-|—)\s*([0-9]+(?:\.[0-9]+)?)\s*V"
)
_LOAD_RE = re.compile(r"负载\s*([0-9]+(?:\.[0-9]+)?)\s*(kΩ|KΩ|k|Ω)")
_BW_RE = re.compile(r"带宽\s*([0-9]+(?:\.[0-9]+)?)\s*(MHz|kHz|Hz)")
_CUTOFF_RE = re.compile(r"截止(?:频率)?\s*(?:为|是)?\s*([0-9]+(?:\.[0-9]+)?)\s*(kHz|Hz|Hz)")
_LED_VF_RE = re.compile(r"(?:正向压降|压降)\s*([0-9]+(?:\.[0-9]+)?)\s*V")
_DUTY_RE = re.compile(r"占空比\s*([0-9]+(?:\.[0-9]+)?)\s*%")
_TEMP_RE = re.compile(r"(-?[0-9]+(?:\.[0-9]+)?)\s*(?:到|至|~|-)\s*(-?[0-9]+(?:\.[0-9]+)?)\s*°?C")


def _span_from_match(text: str, match: re.Match, group: int = 0) -> SpanMatch:
    start, end = match.span(group)
    return SpanMatch(start, end, text[start:end])


def _voltage_matches(text: str) -> list[tuple[float, SpanMatch]]:
    result: list[tuple[float, SpanMatch]] = []
    for match in _VOLTAGE_RE.finditer(text):
        result.append((float(match.group(1)), _span_from_match(text, match)))
    return result


def _first_freq(text: str) -> _Match | None:
    match = _FREQ_RE.search(text)
    if not match:
        return None
    value = float(match.group(1)) * _scale(match.group(2))
    return _Match(value, _span_from_match(text, match), "Hz")


def _current_matches(text: str) -> list[tuple[float, SpanMatch, str]]:
    result: list[tuple[float, SpanMatch, str]] = []
    for match in _MA_RE.finditer(text):
        result.append((float(match.group(1)) / 1000.0, _span_from_match(text, match), "A"))
    for match in _A_RE.finditer(text):
        result.append((float(match.group(1)), _span_from_match(text, match), "A"))
    result.sort(key=lambda item: item[1].start)
    return result


def _scale(unit: str) -> float:
    return {"Hz": 1.0, "kHz": 1e3, "MHz": 1e6}.get(unit, 1.0)


def _keyword_span(text: str, terms: list[str]) -> tuple[str, SpanMatch] | None:
    for term in terms:
        span = find_span(text, re.escape(term))
        if span is not None:
            return term, span
    return None


def _detect_terms(text: str, mapping: dict[str, list[str]]) -> list[str]:
    found: list[str] = []
    for key, terms in mapping.items():
        if any(term in text for term in terms):
            found.append(key)
    return found


def _finish_parameter_status(family: str | None, fields: dict[str, FieldValue]) -> str:
    if family is None:
        return "NOT_CHECKED"
    return "OK" if not missing_planning_groups(family, fields) else "NEEDS_INPUT"


def _add_planning_missing(builder: IRBuilder) -> None:
    if builder.family is None:
        return
    for group in missing_planning_groups(builder.family, builder.fields):
        for path in group:
            builder.add_missing(path, "planning_required")


# ------------------------------------------------------------------ 拓扑构建
def _build_555(text: str) -> RequirementIR:
    builder = IRBuilder(
        text,
        family="timing.astable_555",
        function="oscillate_astable",
        terms=_detect_terms(
            text,
            {
                "555_timer": ["555"],
                "astable": ["无稳态", "多谐", "振荡"],
                "led_output": ["LED", "发光二极管", "灯"],
            },
        ),
    )
    voltages = _voltage_matches(text)
    if voltages:
        value, span = voltages[0]
        builder.explicit("power.rails[0].voltage", value, span, "regex:supply_voltage", unit="V")
    else:
        builder.add_missing("power.rails[0].voltage", "planning_required")
    freq = _first_freq(text)
    if freq:
        builder.explicit("performance.frequency", freq.value, freq.span, "regex:frequency", unit="Hz")
    else:
        builder.add_missing("performance.frequency", "planning_required")
    output = _keyword_span(text, ["LED", "发光二极管", "灯"])
    if output:
        builder.explicit("io.outputs[0].type", "LED", output[1], "keyword:led_output", unit=None)
    else:
        builder.add_missing("io.outputs[0].type", "planning_required")
    currents = _current_matches(text)
    if currents:
        value, span, unit = currents[0]
        builder.explicit("performance.output_current", value, span, "regex:output_current", unit=unit)
    else:
        builder.assumed(
            "performance.output_current",
            0.01,
            "输入未给出 LED 电流，按 10mA 典型值规划，仅用于可行性判断。",
            unit="A",
        )
    duty = _DUTY_RE.search(text)
    if duty:
        builder.explicit(
            "performance.duty_cycle", float(duty.group(1)), _span_from_match(text, duty),
            "regex:duty", unit="%",
        )
    _add_planning_missing(builder)
    builder.mark_missing_unknown()
    parameter = _finish_parameter_status(builder.family, builder.fields)
    overall = "OK" if parameter == "OK" else "NEEDS_INPUT"
    return builder.build(
        classification_status="OK",
        parameter_status=parameter,
        overall_status=overall,
        device_hint="555_timer",
    )


def _build_buffer(text: str) -> RequirementIR:
    builder = IRBuilder(
        text,
        family="analog.buffer_unity",
        function="voltage_buffer",
        terms=_detect_terms(
            text,
            {
                "opamp": ["运放", "运算放大器"],
                "buffer": ["缓冲", "跟随", "单位增益"],
                "analog": ["模拟", "电压"],
            },
        ),
    )
    signal = _keyword_span(text, ["运放", "缓冲", "跟随"])
    if signal:
        signal_ev = builder.explicit(
            "io.inputs[0].signal_type", "analog_voltage", signal[1], "keyword:analog_voltage"
        )
        signal_ids = list(signal_ev.evidence_ids)
    else:
        signal_ids = []
    builder.derived(
        "performance.gain",
        1.0,
        "buffer_unity_gain",
        signal_ids,
        unit=None,
    )
    voltages = _voltage_matches(text)
    if voltages:
        value, span = voltages[0]
        builder.explicit("power.rails[0].voltage", value, span, "regex:supply_voltage", unit="V")
    else:
        builder.add_missing("power.rails[0].voltage", "planning_required")
    range_match = _RANGE_RE.search(text)
    input_range_ev = None
    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        input_range_ev = builder.explicit(
            "io.inputs[0].range",
            {"min": low, "max": high},
            _span_from_match(text, range_match),
            "regex:input_range",
            unit="V",
            operator="RANGE",
        )
        builder.derived(
            "io.outputs[0].range",
            {"min": low, "max": high},
            "unity_gain_output_range",
            list(input_range_ev.evidence_ids),
            unit="V",
            operator="RANGE",
        )
    else:
        builder.add_missing("io.inputs[0].range", "planning_required")
    load = _LOAD_RE.search(text)
    if load:
        multiplier = 1000.0 if load.group(2) in ("kΩ", "KΩ", "k") else 1.0
        builder.explicit(
            "io.outputs[0].load",
            float(load.group(1)) * multiplier,
            _span_from_match(text, load),
            "regex:load",
            unit="ohm",
        )
    else:
        builder.add_missing("io.outputs[0].load", "planning_required")
    bw = _BW_RE.search(text)
    if bw:
        builder.explicit(
            "performance.bandwidth",
            float(bw.group(1)) * _scale(bw.group(2)),
            _span_from_match(text, bw),
            "regex:bandwidth",
            unit="Hz",
        )
    else:
        builder.add_missing("performance.bandwidth", "planning_required")
    builder.assumed(
        "performance.gain_tolerance",
        1.0,
        "单位增益缓冲器典型增益误差 ±1%，仅作规划假设。",
        unit="%",
    )
    builder.assumed(
        "constraints.temperature_c",
        {"min": -20.0, "max": 70.0},
        "未给出温度范围，按商业级 -20–70°C 规划。",
        unit="°C",
        operator="RANGE",
    )
    builder.derived_device_constraints = {
        "analog.buffer_unity": {
            "selection_status": "NOT_STARTED",
            "required_device_constraints": [
                "input_common_mode_range",
                "output_swing",
                "gbw",
                "slew_rate",
                "input_offset_voltage",
            ],
            "note": "器件参数由 M4.2 在选型后核验，M4.1 不选型",
        }
    }
    _add_planning_missing(builder)
    builder.mark_missing_unknown()
    parameter = _finish_parameter_status(builder.family, builder.fields)
    overall = "OK" if parameter == "OK" else "NEEDS_INPUT"
    return builder.build(
        classification_status="OK",
        parameter_status=parameter,
        overall_status=overall,
    )


def _build_lowpass(text: str) -> RequirementIR:
    builder = IRBuilder(
        text,
        family="analog.lowpass_rc",
        function="low_pass_filter",
        terms=_detect_terms(text, {"lowpass": ["低通"], "rc": ["RC"]}),
    )
    signal = _keyword_span(text, ["低通", "RC"])
    if signal:
        builder.explicit(
            "io.inputs[0].signal_type", "analog", signal[1], "keyword:analog_signal"
        )
    cutoff = _CUTOFF_RE.search(text)
    if cutoff:
        builder.explicit(
            "performance.cutoff_frequency",
            float(cutoff.group(1)) * _scale(cutoff.group(2)),
            _span_from_match(text, cutoff),
            "regex:cutoff_frequency",
            unit="Hz",
        )
    else:
        builder.add_missing("performance.cutoff_frequency", "planning_required")
    builder.add_missing("io.inputs[0].source_impedance", "planning_required")
    builder.add_missing("io.outputs[0].load", "planning_required")
    builder.mark_missing_unknown()
    parameter = "NEEDS_INPUT"
    return builder.build(
        classification_status="OK",
        parameter_status=parameter,
        overall_status="NEEDS_INPUT",
        implementation_hint="RC",
    )


def _build_led(text: str) -> RequirementIR:
    builder = IRBuilder(
        text,
        family="led.constant_current",
        function="constant_current_drive",
        terms=_detect_terms(text, {"constant_current": ["恒流"], "led": ["LED", "发光二极管"]}),
    )
    led = _keyword_span(text, ["LED", "发光二极管"])
    if led:
        builder.explicit("io.outputs[0].type", "LED", led[1], "keyword:led_output")
    else:
        builder.add_missing("io.outputs[0].type", "planning_required")
    currents = _current_matches(text)
    if currents:
        value, span, unit = currents[0]
        builder.explicit(
            "performance.output_current", value, span, "regex:output_current", unit=unit
        )
    else:
        builder.add_missing("performance.output_current", "classification_required")
    voltages = _voltage_matches(text)
    if voltages:
        value, span = voltages[0]
        builder.explicit("power.rails[0].voltage", value, span, "regex:supply_voltage", unit="V")
    else:
        builder.add_missing("power.rails[0].voltage", "planning_required")
    builder.add_missing("power.current_capability", "planning_required")
    vf = _LED_VF_RE.search(text)
    if vf:
        builder.explicit(
            "io.outputs[0].led_forward_voltage",
            float(vf.group(1)),
            _span_from_match(text, vf),
            "regex:led_forward_voltage",
            unit="V",
        )
    else:
        builder.add_missing("io.outputs[0].led_forward_voltage", "planning_required")
    config = _keyword_span(text, ["串联", "并联", "单颗"])
    if config:
        builder.explicit(
            "io.outputs[0].string_config", config[0], config[1], "keyword:string_config"
        )
    else:
        builder.add_missing("io.outputs[0].string_config", "planning_required")
    builder.mark_missing_unknown()
    parameter = _finish_parameter_status(builder.family, builder.fields)
    return builder.build(
        classification_status="OK",
        parameter_status=parameter,
        overall_status="NEEDS_INPUT" if parameter != "OK" else "OK",
    )


def _build_power(text: str, *, ldo_hint: bool) -> RequirementIR:
    voltages = _voltage_matches(text)
    input_v = voltages[0][0] if len(voltages) >= 1 else None
    output_v = voltages[1][0] if len(voltages) >= 2 else None
    builder = IRBuilder(
        text,
        family="power.ldo_linear" if ldo_hint else None,
        function="voltage_regulation",
        terms=_detect_terms(
            text, {"regulation": ["电源", "稳压", "转"], "ldo": ["LDO", "线性"], "buck": ["Buck", "buck", "开关"]}
        ),
    )
    if input_v is not None:
        builder.explicit(
            "power.input.voltage", input_v, voltages[0][1], "regex:input_voltage",
            unit="V", priority="planning_required",
        )
    if output_v is not None:
        builder.explicit(
            "power.output.voltage", output_v, voltages[1][1], "regex:output_voltage",
            unit="V", priority="planning_required",
        )
    currents = _current_matches(text)
    if currents:
        value, span, unit = currents[0]
        builder.explicit(
            "power.output.current", value, span, "regex:output_current",
            unit=unit, priority="planning_required",
        )
    builder.add_missing("power.input.voltage_range", "planning_required")
    builder.add_missing("constraints.ambient_temperature_c", "planning_required")
    builder.add_missing("constraints.topology_preference", "topology_choice", "NEEDS_CONFIRMATION")
    builder.mark_missing_unknown()
    candidates = [
        Candidate(
            family="power.ldo_linear",
            supported=True,
            rationale="输入输出压差允许线性稳压，但需确认效率/热约束",
        ),
        Candidate(
            family="power.buck_switching",
            supported=False,
            rationale="候选路径，M4.1 不宣称可进入 M4.2",
        ),
    ]
    if ldo_hint:
        parameter = _finish_parameter_status(builder.family, builder.fields)
        return builder.build(
            classification_status="OK",
            parameter_status=parameter,
            overall_status="NEEDS_INPUT" if parameter != "OK" else "OK",
            candidates=candidates,
            implementation_hint="linear_ldo",
        )
    return builder.build(
        classification_status="NEEDS_INPUT",
        parameter_status="NOT_CHECKED",
        overall_status="NEEDS_INPUT",
        candidates=candidates,
        confirmation_required=True,
    )


def _build_blink_ambiguous(text: str) -> RequirementIR:
    builder = IRBuilder(
        text,
        family=None,
        function="blink_unspecified",
        terms=_detect_terms(text, {"blink": ["闪灯", "闪烁"]}),
    )
    builder.add_missing("power.rails[0].voltage", "planning_required")
    builder.add_missing("performance.frequency", "planning_required")
    builder.add_missing("io.outputs[0].type", "planning_required")
    builder.add_missing("topology.family", "topology_choice", "NEEDS_CONFIRMATION")
    builder.mark_missing_unknown()
    return builder.build(
        classification_status="NEEDS_INPUT",
        parameter_status="NOT_CHECKED",
        overall_status="NEEDS_INPUT",
        candidates=[
            Candidate(
                family="timing.astable_555",
                supported=True,
                rationale="可能的实现之一，但必须由用户确认，不能因“闪灯”自动归类",
            ),
            Candidate(
                family="led.constant_current",
                supported=True,
                rationale="若用户只要求恒亮或恒流驱动，需要另行确认",
            ),
        ],
        confirmation_required=True,
    )


def _build_unsupported(
    text: str, *, reason: str, terms: list[str], candidate_family: str | None = None
) -> RequirementIR:
    builder = IRBuilder(text, family=None, function="unsupported", terms=terms)
    return builder.build(
        classification_status="UNSUPPORTED",
        parameter_status="UNSUPPORTED",
        overall_status="UNSUPPORTED",
        candidates=(
            [
                Candidate(
                    family=candidate_family,
                    supported=False,
                    rationale="拓扑族不受 M4.1/M4.2 支持",
                )
            ]
            if candidate_family
            else []
        ),
        unsupported=UnsupportedInfo(
            reason=reason,
            detected_terms=list(terms),
            candidate_family=candidate_family,
        ),
    )


# ------------------------------------------------------------------ 主入口
_COMPARATOR_TERMS = ("比较器", "comparator")
_POWER_TERMS = ("电源", "稳压", "LDO", "Buck", "buck", "转")
_BLINK_TERMS = ("闪灯", "闪烁")


def parse_ir(text: str, *, rule_set_version: str = RULE_SET_VERSION) -> RequirementIR:
    """确定性解析。rule_set_version 进入 IR，便于规则升级后的对比。"""
    if rule_set_version != RULE_SET_VERSION:
        # 当前只实现一个版本；显式拒绝，避免报告混淆。
        raise ValueError(f"unsupported rule_set_version: {rule_set_version}")
    if any(term in text for term in _COMPARATOR_TERMS):
        return _build_unsupported(
            text,
            reason="COMPARATOR_NOT_SUPPORTED",
            terms=[term for term in _COMPARATOR_TERMS if term in text],
            candidate_family="analog.comparator",
        )
    if "555" in text and any(term in text for term in ("无稳态", "多谐", "振荡")):
        return _build_555(text)
    if any(term in text for term in ("运放", "缓冲", "跟随", "单位增益")):
        return _build_buffer(text)
    if ("低通" in text) or ("RC" in text.upper() and "滤波" in text):
        return _build_lowpass(text)
    if "恒流" in text and ("LED" in text.upper() or "发光二极管" in text):
        return _build_led(text)
    if any(term in text for term in _POWER_TERMS) and len(_voltage_matches(text)) >= 2:
        return _build_power(text, ldo_hint=("LDO" in text or "线性" in text))
    if any(term in text for term in _BLINK_TERMS):
        return _build_blink_ambiguous(text)
    return _build_unsupported(
        text,
        reason="NO_MATCHING_TOPOLOGY",
        terms=[term for term in ("5G", "基站", "电机", "比较器") if term in text],
    )


# --------------------------------------------------------------- 固定回归集
FIXED_CASES: list[dict[str, Any]] = [
    {
        "id": "R1",
        "text": "设计一个 5V 供电的 555 无稳态多谐振荡器，驱动一颗红色 LED 以约 1Hz 闪烁。",
        "family": "timing.astable_555",
        "classification": "OK",
        "parameter": "OK",
        "overall": "OK",
        "missing": [],
    },
    {
        "id": "R2",
        "text": "设计一个 5V 单电源运放电压缓冲器，输入 0.5V 到 3.5V，负载 10kΩ，带宽 1MHz。",
        "family": "analog.buffer_unity",
        "classification": "OK",
        "parameter": "OK",
        "overall": "OK",
        "missing": [],
    },
    {
        "id": "R3",
        "text": "设计一个 RC 低通滤波器，截止频率 1kHz。",
        "family": "analog.lowpass_rc",
        "classification": "OK",
        "parameter": "NEEDS_INPUT",
        "overall": "NEEDS_INPUT",
        "missing": ["io.inputs[0].source_impedance", "io.outputs[0].load"],
    },
    {
        "id": "R4",
        "text": "设计一个 5V 转 3.3V、500mA 的电源。",
        "family": None,
        "classification": "NEEDS_INPUT",
        "parameter": "NOT_CHECKED",
        "overall": "NEEDS_INPUT",
        "missing": [
            "power.input.voltage_range",
            "constraints.ambient_temperature_c",
            "constraints.topology_preference",
        ],
    },
    {
        "id": "R5",
        "text": "设计一个红色 LED 恒流驱动电路，电流 10mA。",
        "family": "led.constant_current",
        "classification": "OK",
        "parameter": "NEEDS_INPUT",
        "overall": "NEEDS_INPUT",
        "missing": [
            "power.rails[0].voltage",
            "power.current_capability",
            "io.outputs[0].led_forward_voltage",
            "io.outputs[0].string_config",
        ],
    },
    {
        "id": "R6",
        "text": "做个闪灯。",
        "family": None,
        "classification": "NEEDS_INPUT",
        "parameter": "NOT_CHECKED",
        "overall": "NEEDS_INPUT",
        "missing": [
            "power.rails[0].voltage",
            "performance.frequency",
            "io.outputs[0].type",
            "topology.family",
        ],
    },
    {
        "id": "R7",
        "text": "设计一个 5V 输入、3.3V 输出、1A 的电源。",
        "family": None,
        "classification": "NEEDS_INPUT",
        "parameter": "NOT_CHECKED",
        "overall": "NEEDS_INPUT",
        "missing": [
            "power.input.voltage_range",
            "constraints.ambient_temperature_c",
            "constraints.topology_preference",
        ],
    },
    {
        "id": "R9",
        "text": "不要用运放，做个比较器。",
        "family": None,
        "classification": "UNSUPPORTED",
        "parameter": "UNSUPPORTED",
        "overall": "UNSUPPORTED",
        "missing": [],
    },
    {
        "id": "R10",
        "text": "设计一个 5G 基站。",
        "family": None,
        "classification": "UNSUPPORTED",
        "parameter": "UNSUPPORTED",
        "overall": "UNSUPPORTED",
        "missing": [],
    },
]

R8_VARIANTS = ("5V", "5 V", "5伏", "5.0V")
R8_TEMPLATE = "{voltage} 供电的 555 无稳态多谐振荡器，约 1Hz 驱动红色 LED。"


def fixed_case_map() -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in FIXED_CASES}


__all__ = [
    "FIXED_CASES",
    "R8_TEMPLATE",
    "R8_VARIANTS",
    "fixed_case_map",
    "parse_ir",
]
