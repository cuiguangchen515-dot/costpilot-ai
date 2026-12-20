"""S0：确定性的自然语言需求解析器。

M3.1 不调用外部 LLM：固定案例的解析由可审计的规则完成，保证同一输入
永远得到同一份 Requirement。后续可在不改数据契约的前提下替换为 LLM 适配器。
"""
from __future__ import annotations

import re
import unicodedata

from .models import (
    AcceptanceCriteria,
    DesignConstraints,
    ExtractionEvidence,
    FunctionSpec,
    OutputSpec,
    Requirement,
    Supply,
)


class RequirementParseError(ValueError):
    """输入超出 M3.1 支持范围（例如不是 555 无稳态电路）。"""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__("; ".join(reasons))


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", text).strip()


def _cn_int(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    if token in _CN_DIGITS:
        return _CN_DIGITS[token]
    return None


def _find_float(pattern: str, text: str) -> tuple[float, str] | None:
    m = re.search(pattern, text)
    if not m:
        return None
    return float(m.group(1)), m.group(0)


def parse_requirement(input_text: str) -> Requirement:
    text = normalize_text(input_text)
    evidence: list[ExtractionEvidence] = []
    assumptions: list[str] = []
    open_questions: list[str] = []

    if "555" not in text:
        raise RequirementParseError(["仅支持 NE555 定时器电路：输入中未找到 '555'"])
    if "无稳态" not in text and "多谐振荡" not in text and "振荡器" not in text:
        raise RequirementParseError(["仅支持 NE555 无稳态多谐振荡器：未找到 '无稳态' 或 '多谐振荡'"])
    if "单稳态" in text:
        raise RequirementParseError(["M3.1 仅支持无稳态模式，不支持单稳态"])

    evidence.append(
        ExtractionEvidence(
            field="circuit_type",
            value="ne555_astable",
            rule="keyword:ne555_astable",
            matched_text="555" + ("无稳态" if "无稳态" in text else "多谐振荡"),
        )
    )

    # 供电电压
    supply = _find_float(r"(?<![0-9A-Za-z.])([0-9]+(?:\.[0-9]+)?)\s*V(?!\s*Hz|[A-Za-z])", text)
    if supply is None:
        open_questions.append("供电电压未给出（需要形如 '5V' 的明确电压）")
        voltage = 5.0
        evidence.append(ExtractionEvidence(field="supply.voltage_v", value="5.0", rule="default:supply_voltage", matched_text=""))
    else:
        voltage, matched = supply
        evidence.append(ExtractionEvidence(field="supply.voltage_v", value=f"{voltage:g}", rule="regex:supply_voltage", matched_text=matched))

    # 电源容差
    tol = _find_float(r"±\s*([0-9]+(?:\.[0-9]+)?)\s*%", text)
    if tol is None:
        tolerance_pct = 5.0
        assumptions.append("输入未给出电源容差，按 ±5% 验收。")
        evidence.append(ExtractionEvidence(field="supply.tolerance_pct", value="5.0", rule="default:supply_tolerance", matched_text=""))
    else:
        tolerance_pct, matched = tol
        evidence.append(ExtractionEvidence(field="supply.tolerance_pct", value=f"{tolerance_pct:g}", rule="regex:supply_tolerance", matched_text=matched))

    # 闪烁频率
    freq_match = re.search(r"(约\s*)?([0-9]+(?:\.[0-9]+)?)\s*Hz", text)
    if freq_match is None:
        open_questions.append("闪烁频率未给出（需要形如 '1Hz' 的明确频率）")
        target_hz = 1.0
        approx = True
        evidence.append(ExtractionEvidence(field="acceptance.frequency", value="1.0", rule="default:frequency", matched_text=""))
    else:
        target_hz = float(freq_match.group(2))
        matched = freq_match.group(0)
        approx = "约" in matched
        evidence.append(ExtractionEvidence(field="acceptance.frequency", value=f"{target_hz:g}", rule="regex:frequency", matched_text=matched))
    if approx:
        f_min, f_max = round(target_hz * 0.5, 6), round(target_hz * 2.0, 6)
        assumptions.append(f"输入为'约 {target_hz:g}Hz'，按 {f_min:g}–{f_max:g}Hz 验收。")
    else:
        f_min, f_max = round(target_hz * 0.9, 6), round(target_hz * 1.1, 6)

    # 占空比
    duty = re.search(r"占空比\s*([0-9]+(?:\.[0-9]+)?)\s*%?\s*[-~至到]\s*([0-9]+(?:\.[0-9]+)?)\s*%", text)
    if duty:
        duty_min, duty_max = float(duty.group(1)), float(duty.group(2))
        evidence.append(ExtractionEvidence(field="acceptance.duty", value=f"{duty_min:g}-{duty_max:g}", rule="regex:duty_range", matched_text=duty.group(0)))
    else:
        duty_min, duty_max = 40.0, 60.0
        assumptions.append("输入未指定占空比，按 555 无稳态典型 40–60% 验收。")
        evidence.append(ExtractionEvidence(field="acceptance.duty", value="40-60", rule="default:duty_range", matched_text=""))

    # LED 颜色
    if "红色" in text or "红光" in text:
        led_color = "红色"
        evidence.append(ExtractionEvidence(field="outputs.color", value="red", rule="keyword:led_red", matched_text="红色" if "红色" in text else "红光"))
    elif any(c in text for c in ("绿色", "蓝色", "黄色", "白色", "橙色")):
        raise RequirementParseError(["M3.1 固定案例仅支持红色 LED"])
    else:
        led_color = "红色"
        assumptions.append("输入未指定 LED 颜色，按红色 LED 验收。")
        evidence.append(ExtractionEvidence(field="outputs.color", value="red", rule="default:led_red", matched_text=""))

    # LED 数量
    qty_match = re.search(r"([一二两三四五六七八九十0-9]+)\s*(?:颗|只)", text)
    quantity = 1
    if qty_match:
        parsed = _cn_int(qty_match.group(1))
        if parsed is not None:
            quantity = parsed
        evidence.append(ExtractionEvidence(field="outputs.quantity", value=str(quantity), rule="regex:led_quantity", matched_text=qty_match.group(0)))
    if quantity != 1:
        raise RequirementParseError([f"M3.1 固定案例仅支持 1 颗 LED，输入为 {quantity} 颗"])

    # LED 电流
    current = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(?:-|~|至|到)\s*([0-9]+(?:\.[0-9]+)?)\s*mA", text)
    if current:
        led_min_ma, led_max_ma = float(current.group(1)), float(current.group(2))
        evidence.append(ExtractionEvidence(field="acceptance.led_current", value=f"{led_min_ma:g}-{led_max_ma:g}", rule="regex:led_current_range", matched_text=current.group(0)))
    else:
        led_min_ma, led_max_ma = 4.0, 10.0
        assumptions.append("输入未指定 LED 工作电流，按 4–10mA（0603 红色 LED 可见亮度）验收。")
        evidence.append(ExtractionEvidence(field="acceptance.led_current", value="4-10", rule="default:led_current_range", matched_text=""))

    # 真实器件 / 可编辑原理图
    real_parts = "真实" in text and ("可采购" in text or "器件" in text)
    if real_parts:
        evidence.append(ExtractionEvidence(field="constraints.real_parts_only", value="true", rule="keyword:real_parts", matched_text="真实可采购器件"))
    else:
        assumptions.append("未明确要求真实器件，仍按系统库真实器件执行（M3.1 硬约束）。")
        evidence.append(ExtractionEvidence(field="constraints.real_parts_only", value="true", rule="default:real_parts", matched_text=""))

    editable = ("编辑" in text) or ("可编辑" in text)
    if editable:
        evidence.append(ExtractionEvidence(field="constraints.editable_schematic", value="true", rule="keyword:editable", matched_text="编辑"))
    else:
        assumptions.append("未明确要求可编辑原理图，仍按可编辑原生工程规划。")
        evidence.append(ExtractionEvidence(field="constraints.editable_schematic", value="true", rule="default:editable", matched_text=""))

    assumptions.extend(
        [
            "LED 采用共阴接法：LED1.1=A 经限流电阻接 555 OUT，LED1.2=K 接 GND（引脚名以真实库符号为准）。",
            "555 输出高电平按 VOH=3.3–4.0V 估算（5V 供电、10mA 负载量级）。",
            "温度范围按商业级 -20–70°C 规划。",
        ]
    )

    supply_current_max_ma = 200.0
    evidence.append(ExtractionEvidence(field="supply.current_max_ma", value="200", rule="default:supply_current_budget", matched_text=""))

    return Requirement(
        title=f"{voltage:g}V NE555 LED 闪烁器",
        summary=f"{voltage:g}V 供电，NE555 无稳态多谐振荡器，{led_color} LED 约 {target_hz:g}Hz 闪烁。",
        circuit_type="ne555_astable",
        supply=Supply(voltage_v=voltage, tolerance_pct=tolerance_pct, current_max_ma=supply_current_max_ma),
        functions=[FunctionSpec(id="OSC", description=f"产生约 {target_hz:g}Hz 方波驱动 LED 闪烁", outputs=["LED1"])],
        outputs=[OutputSpec(name="LED1", type="visual", behavior=f"约 {target_hz:g}Hz 闪烁", load_ma=led_max_ma)],
        constraints=DesignConstraints(
            real_parts_only=True,
            editable_schematic=True,
            temperature_c=[-20.0, 70.0],
            acceptance=AcceptanceCriteria(
                frequency_min_hz=f_min,
                frequency_max_hz=f_max,
                duty_min_pct=duty_min,
                duty_max_pct=duty_max,
                led_current_min_ma=led_min_ma,
                led_current_max_ma=led_max_ma,
            ),
        ),
        assumptions=assumptions,
        open_questions=open_questions,
        status="NEEDS_REVIEW" if open_questions else "OK",
        extraction=evidence,
    )


__all__ = ["RequirementParseError", "normalize_text", "parse_requirement"]
