"""M4.1 回归语料：扩展集与 Held-out（只含需求文本与预期，不含 EDA）。"""
from __future__ import annotations

from typing import Any

# 扩展集：带 required 字段期望，用于 precision / recall。
EXPANDED_CASES: list[dict[str, Any]] = [
    {
        "id": "E1",
        "text": "设计一个 12V 供电的 555 无稳态多谐振荡器，驱动红色 LED，频率 2Hz。",
        "family": "timing.astable_555",
        "status": {"classification_status": "OK", "parameter_status": "OK", "overall_status": "OK"},
        "missing": [],
        "required": {
            "power.rails[0].voltage": 12.0,
            "performance.frequency": 2.0,
            "io.outputs[0].type": "LED",
            "performance.output_current": 0.01,
        },
    },
    {
        "id": "E2",
        "text": "3.3V 的 555 多谐振荡器，1kHz 输出。",
        "family": "timing.astable_555",
        "status": {
            "classification_status": "OK",
            "parameter_status": "NEEDS_INPUT",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": ["io.outputs[0].type"],
        "required": {
            "power.rails[0].voltage": 3.3,
            "performance.frequency": 1000.0,
            "performance.output_current": 0.01,
        },
    },
    {
        "id": "E3",
        "text": "5V 运放缓冲器，输入 0 到 3V，负载 1kΩ，带宽 100kHz。",
        "family": "analog.buffer_unity",
        "status": {"classification_status": "OK", "parameter_status": "OK", "overall_status": "OK"},
        "missing": [],
        "required": {
            "power.rails[0].voltage": 5.0,
            "performance.gain": 1.0,
            "io.inputs[0].signal_type": "analog_voltage",
            "io.inputs[0].range": {"min": 0.0, "max": 3.0},
            "io.outputs[0].load": 1000.0,
            "performance.bandwidth": 100000.0,
        },
    },
    {
        "id": "E4",
        "text": "5V 单电源电压跟随器，输入 1V 到 4V，负载 10kΩ，带宽 500kHz。",
        "family": "analog.buffer_unity",
        "status": {"classification_status": "OK", "parameter_status": "OK", "overall_status": "OK"},
        "missing": [],
        "required": {
            "power.rails[0].voltage": 5.0,
            "performance.gain": 1.0,
            "io.inputs[0].signal_type": "analog_voltage",
            "io.inputs[0].range": {"min": 1.0, "max": 4.0},
            "io.outputs[0].load": 10000.0,
            "performance.bandwidth": 500000.0,
        },
    },
    {
        "id": "E5",
        "text": "RC 低通滤波器，截止频率 100Hz。",
        "family": "analog.lowpass_rc",
        "status": {
            "classification_status": "OK",
            "parameter_status": "NEEDS_INPUT",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": ["io.inputs[0].source_impedance", "io.outputs[0].load"],
        "required": {
            "performance.cutoff_frequency": 100.0,
            "io.inputs[0].signal_type": "analog",
        },
    },
    {
        "id": "E6",
        "text": "设计 RC 低通，截止 10kHz。",
        "family": "analog.lowpass_rc",
        "status": {
            "classification_status": "OK",
            "parameter_status": "NEEDS_INPUT",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": ["io.inputs[0].source_impedance", "io.outputs[0].load"],
        "required": {
            "performance.cutoff_frequency": 10000.0,
            "io.inputs[0].signal_type": "analog",
        },
    },
    {
        "id": "E7",
        "text": "设计一个 12V 转 5V、2A 的电源。",
        "family": None,
        "status": {
            "classification_status": "NEEDS_INPUT",
            "parameter_status": "NOT_CHECKED",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": [
            "power.input.voltage_range",
            "constraints.ambient_temperature_c",
            "constraints.topology_preference",
        ],
        "required": {
            "power.input.voltage": 12.0,
            "power.output.voltage": 5.0,
            "power.output.current": 2.0,
        },
    },
    {
        "id": "E8",
        "text": "24V 转 12V、1.5A 的电源。",
        "family": None,
        "status": {
            "classification_status": "NEEDS_INPUT",
            "parameter_status": "NOT_CHECKED",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": [
            "power.input.voltage_range",
            "constraints.ambient_temperature_c",
            "constraints.topology_preference",
        ],
        "required": {
            "power.input.voltage": 24.0,
            "power.output.voltage": 12.0,
            "power.output.current": 1.5,
        },
    },
    {
        "id": "E9",
        "text": "绿色 LED 恒流驱动，电流 20mA。",
        "family": "led.constant_current",
        "status": {
            "classification_status": "OK",
            "parameter_status": "NEEDS_INPUT",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": [
            "power.rails[0].voltage",
            "power.current_capability",
            "io.outputs[0].led_forward_voltage",
            "io.outputs[0].string_config",
        ],
        "required": {
            "performance.output_current": 0.02,
            "io.outputs[0].type": "LED",
        },
    },
    {
        "id": "E10",
        "text": "蓝色 LED 恒流电路，5mA。",
        "family": "led.constant_current",
        "status": {
            "classification_status": "OK",
            "parameter_status": "NEEDS_INPUT",
            "overall_status": "NEEDS_INPUT",
        },
        "missing": [
            "power.rails[0].voltage",
            "power.current_capability",
            "io.outputs[0].led_forward_voltage",
            "io.outputs[0].string_config",
        ],
        "required": {
            "performance.output_current": 0.005,
            "io.outputs[0].type": "LED",
        },
    },
]

# Held-out：只报告拓扑族与总状态，不与扩展集混合。
HELD_OUT_CASES: list[dict[str, Any]] = [
    {"id": "H01", "text": "设计一个 9V 的 555 无稳态振荡器，驱动 LED，约 5Hz。", "family": "timing.astable_555", "overall": "OK"},
    {"id": "H02", "text": "555 多谐振荡器，12V 供电，2Hz，红色 LED。", "family": "timing.astable_555", "overall": "OK"},
    {"id": "H03", "text": "使用 NE555 做无稳态多谐振荡，5V，1kHz，LED。", "family": "timing.astable_555", "overall": "OK"},
    {"id": "H04", "text": "5伏 供电的 555 振荡器，0.5Hz 闪灯，LED。", "family": "timing.astable_555", "overall": "OK"},
    {"id": "H05", "text": "15V 555 无稳态，10Hz，LED 指示灯。", "family": "timing.astable_555", "overall": "OK"},
    {"id": "H06", "text": "3V 555 无稳态多谐振荡器，100Hz 驱动 LED。", "family": "timing.astable_555", "overall": "OK"},
    {"id": "H07", "text": "5V 运放电压跟随器，输入 0.2V 到 4V，负载 2kΩ，带宽 200kHz。", "family": "analog.buffer_unity", "overall": "OK"},
    {"id": "H08", "text": "12V 单电源缓冲器，输入 1V 到 9V，负载 10kΩ，带宽 1MHz。", "family": "analog.buffer_unity", "overall": "OK"},
    {"id": "H09", "text": "5V 单位增益缓冲，输入 0.5V 到 3V，负载 5kΩ，带宽 50kHz。", "family": "analog.buffer_unity", "overall": "OK"},
    {"id": "H10", "text": "9V 运放缓冲器，输入 0V 到 6V，负载 1kΩ，带宽 2MHz。", "family": "analog.buffer_unity", "overall": "OK"},
    {"id": "H11", "text": "3.3V 电压跟随器，输入 0.3V 到 2.8V，负载 4.7kΩ，带宽 300kHz。", "family": "analog.buffer_unity", "overall": "OK"},
    {"id": "H12", "text": "RC 低通滤波，截止 1kHz。", "family": "analog.lowpass_rc", "overall": "NEEDS_INPUT"},
    {"id": "H13", "text": "设计一个 RC 低通滤波器，截止频率 50Hz。", "family": "analog.lowpass_rc", "overall": "NEEDS_INPUT"},
    {"id": "H14", "text": "低通 RC 滤波电路，截止 20kHz。", "family": "analog.lowpass_rc", "overall": "NEEDS_INPUT"},
    {"id": "H15", "text": "RC 低通，截止频率 200Hz。", "family": "analog.lowpass_rc", "overall": "NEEDS_INPUT"},
    {"id": "H16", "text": "低通滤波器 RC，截止 5kHz。", "family": "analog.lowpass_rc", "overall": "NEEDS_INPUT"},
    {"id": "H17", "text": "9V 转 5V、1A 电源。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H18", "text": "5V 转 1.8V、300mA 电源。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H19", "text": "12V 转 3.3V、2A 电源。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H20", "text": "24V 转 5V、3A 电源。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H21", "text": "48V 转 12V、0.5A 电源。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H22", "text": "5V 转 3.3V、800mA。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H23", "text": "红色 LED 恒流 15mA。", "family": "led.constant_current", "overall": "NEEDS_INPUT"},
    {"id": "H24", "text": "白光 LED 恒流驱动 30mA。", "family": "led.constant_current", "overall": "NEEDS_INPUT"},
    {"id": "H25", "text": "绿色 LED 恒流电路，10mA。", "family": "led.constant_current", "overall": "NEEDS_INPUT"},
    {"id": "H26", "text": "蓝色 LED 恒流，25mA。", "family": "led.constant_current", "overall": "NEEDS_INPUT"},
    {"id": "H27", "text": "红外 LED 恒流驱动，50mA。", "family": "led.constant_current", "overall": "NEEDS_INPUT"},
    {"id": "H28", "text": "做个闪灯。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H29", "text": "闪灯电路。", "family": None, "overall": "NEEDS_INPUT"},
    {"id": "H30", "text": "设计一个比较器电路。", "family": None, "overall": "UNSUPPORTED"},
    {"id": "H31", "text": "设计一个 5G 基站电源。", "family": None, "overall": "UNSUPPORTED"},
    {"id": "H32", "text": "设计一个电机驱动电路。", "family": None, "overall": "UNSUPPORTED"},
    {"id": "H33", "text": "做个音频放大器。", "family": None, "overall": "UNSUPPORTED"},
    {"id": "H34", "text": "设计一个 555 单稳态触发器。", "family": None, "overall": "UNSUPPORTED"},
]

__all__ = ["EXPANDED_CASES", "HELD_OUT_CASES"]
