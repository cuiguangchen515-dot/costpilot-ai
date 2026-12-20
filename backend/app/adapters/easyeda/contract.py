"""嘉立创 EDA CLI 适配层的硬性约束（来自 M3.0 实测结论）。

M3.1 本身不执行 EDA 写操作；本模块集中保存 M3.0 已验证的接口行为，
供 M3.2 的「计划 → 执行」层直接复用，避免约束散落在案例代码里。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

SYSTEM_LIBRARY_UUID = "0819f05c4eef4c71ace90d822a990e87"


class EdaResultError(RuntimeError):
    """EDA CLI / API 返回 ok=false 或缺少 value 时抛出。"""


@dataclass(frozen=True)
class EdaRule:
    id: str
    title: str
    statement: str


EDA_RULES: tuple[EdaRule, ...] = (
    EdaRule(
        id="R1",
        title="createProject 后先关闭裸会话",
        statement=(
            "createProject 不会把新工程挂载到当前裸会话；必须 "
            "session close --destroy 后 open --path <工程>.eprj3 再建文档。"
        ),
    ),
    EdaRule(
        id="R2",
        title="打开工程后轮询工程树",
        statement=(
            "getReadyState()==ready 不代表工程树可读；必须轮询 "
            "dmt_Schematic.getAllSchematicsInfo() 直到返回非空。"
        ),
    ),
    EdaRule(
        id="R3",
        title="器件检索路径",
        statement=(
            "使用 lib_Device.search（单关键词）或 getByLcscIds；"
            "batchSearchDevices 在本环境返回结构异常，不可依赖。"
        ),
    ),
    EdaRule(
        id="R4",
        title="统一解包 {ok,value}",
        statement=(
            "sch_SourcePrimitiveComponent.add/get、sch_SourcePin.getGeometry 等返回 "
            "{ok,value}；必须校验 ok 并取 value，不能把外层当结果。"
        ),
    ),
    EdaRule(
        id="R5",
        title="不依赖符号引脚方向",
        statement=(
            "系统库符号的 pin.direction 当前均为 Undefined；"
            "电气校验必须基于引脚编号/名称与网表分组，而不是 direction。"
        ),
    ),
    EdaRule(
        id="R6",
        title="封装随库器件关联带入",
        statement=(
            "Symbol/Footprint/Device/Unique ID 不能通过 properties 覆盖；"
            "封装关系只能由库器件 association 带入，换封装需另行验证 replace。"
        ),
    ),
    EdaRule(
        id="R7",
        title="器件身份以 device UUID 为核心",
        statement=(
            "器件身份以 library.device_uuid + 库内规范名称为核心；"
            "part_number、型号、封装名只作辅助校验字段，不得单独用于解析或认定器件。"
        ),
    ),
    EdaRule(
        id="R8",
        title="规划记录与实际图元记录分开保存",
        statement=(
            "规划路径（正交点列/段数）与实际落盘 LINE/WIRE 图元必须分开记录；"
            "规划段数 ≠ 实际图元数，报告不得混用两者。"
        ),
    ),
    EdaRule(
        id="R9",
        title="WIRE 组才是连通分量",
        statement=(
            "WIRE 组（lineGroup）才是电气连通分量；中段十字交叉不连通；"
            "不同网络共线重叠会静默短接；不得以几何相交或 API success 代替网表比较。"
        ),
    ),
)


def unwrap_ok_value(payload: Mapping[str, Any]) -> Any:
    """校验 ``{ok, value}`` 信封并返回 value；失败抛出 EdaResultError。"""
    if not isinstance(payload, Mapping):
        raise EdaResultError(f"expected an object envelope, got {type(payload).__name__}")
    if payload.get("ok") is not True:
        raise EdaResultError(f"EDA call failed: {payload.get('error')!r}")
    if "value" not in payload:
        raise EdaResultError("EDA call returned ok=true but no value")
    return payload["value"]


__all__ = ["SYSTEM_LIBRARY_UUID", "EDA_RULES", "EdaRule", "EdaResultError", "unwrap_ok_value"]
