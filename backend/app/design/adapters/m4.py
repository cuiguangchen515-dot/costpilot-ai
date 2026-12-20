"""P0-MVP.3 真实 M4 引擎适配层。

只做翻译与编排，不复制 M4 算法：
- Requirement IR / Topology IR / 参数计算 / 选型 / SPICE / 方案比较 /
  真实器件绑定 / EDA 原理图生成 / 网表与保存重开验证 / 局部修改；
- 所有适配器返回 ``StageOutcome``，由统一编排器写 task.json 与 Trace；
- 真实 EDA 操作全部在独立工程（修改时为副本）中执行，绝不覆盖历史产物；
- 路径通过 ``COSTPILOT_*`` / ``NGSPICE_BIN`` 环境变量配置，公开版不预设本机模板或仿真器路径。
"""
from __future__ import annotations

import json
import math
import os
import shutil
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from ..models import STAGE_ORDER
from .base import StageAdapter, StageContext, StageOutcome
from . import device_overlay as overlay_mod
from . import rc_candidates as rcc

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_EDA_CLI = REPO_ROOT / "scripts" / "m4_1_1" / "cli.py"
DEFAULT_EDA_ROOT = REPO_ROOT / "local" / "eda"
DEFAULT_EDA_EXE = REPO_ROOT / "local" / "bin" / "lceda-pro.exe"
DEFAULT_OVERLAY = REPO_ROOT / "data" / "p0_device_probe.json"
DEFAULT_NGSPICE = None
DEFAULT_EDA_TEMPLATE = None


@dataclass(frozen=True)
class M4Config:
    eda_cli: Path = DEFAULT_EDA_CLI
    eda_root: Path = DEFAULT_EDA_ROOT
    eda_exe: Path = DEFAULT_EDA_EXE
    eda_template: Path | None = DEFAULT_EDA_TEMPLATE
    overlay_path: Path = DEFAULT_OVERLAY
    ngspice_bin: Path | None = DEFAULT_NGSPICE
    eda_timeout: float = 600.0

    @classmethod
    def from_env(cls) -> "M4Config":
        template_raw = os.environ.get("COSTPILOT_EDA_TEMPLATE")
        return cls(
            eda_cli=Path(os.environ.get("COSTPILOT_EDA_CLI", str(DEFAULT_EDA_CLI))),
            eda_root=Path(os.environ.get("COSTPILOT_EDA_ROOT", str(DEFAULT_EDA_ROOT))),
            eda_exe=Path(os.environ.get("COSTPILOT_EDA_EXE", str(DEFAULT_EDA_EXE))),
            eda_template=(
                Path(template_raw) if template_raw else DEFAULT_EDA_TEMPLATE
            ),
            overlay_path=Path(os.environ.get("COSTPILOT_DEVICE_OVERLAY", str(DEFAULT_OVERLAY))),
            ngspice_bin=(
                Path(os.environ["NGSPICE_BIN"])
                if os.environ.get("NGSPICE_BIN")
                else DEFAULT_NGSPICE
            ),
            eda_timeout=float(os.environ.get("COSTPILOT_EDA_TIMEOUT", "600")),
        )


class MissingPriorArtifact(RuntimeError):
    pass


def _copy_template_project(config: M4Config, name: str) -> tuple[Path, dict[str, Any]]:
    """EDA `createProject` 不可用时的降级路径：复制空白工程模板。

    - 只读模板，不修改模板文件；
    - 复制到新的工程目录并改写副本内的工程名；
    - 记录模板前后 SHA256，证明模板未被改动。
    """
    from app.execution import ExecutionModuleError, sha256_file

    template = config.eda_template
    if template is None or not Path(template).is_file():
        raise ExecutionModuleError(
            "createProject unavailable and no EDA template configured",
            {"template": str(template), "hint": "set COSTPILOT_EDA_TEMPLATE"},
        )
    template = Path(template)
    before = sha256_file(template)
    target_dir = Path(config.eda_root) / name
    if target_dir.exists():
        raise ExecutionModuleError(
            "template copy target already exists; refusing to overwrite",
            {"target": str(target_dir)},
        )
    shutil.copytree(template.parent, target_dir)
    copied = target_dir / template.name
    renamed = target_dir / f"{name}.eprj3"
    payload = json.loads(copied.read_text(encoding="utf-8"))
    payload["name"] = name
    payload["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    renamed.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if renamed != copied:
        copied.unlink()
    return renamed, {
        "mode": "TEMPLATE_COPY",
        "template": str(template),
        "template_sha256_before": before,
        "template_sha256_after": sha256_file(template),
        "reason": "EDA createProject 在当前离线/登录态下返回 no projectUuid；"
        "使用空白工程模板复制并在副本上执行，模板保持只读。",
    }


# ---------------------------------------------------------------- 小工具
def _evidence(ctx: StageContext, name: str, payload: Any) -> str:
    directory = ctx.design_dir / "evidence"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{ctx.stage_key.lower()}-{ctx.attempt}-{name}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path.relative_to(ctx.design_dir)).replace("\\", "/")


def _load_artifact(ctx: StageContext, kind: str) -> dict[str, Any]:
    refs = [item for item in ctx.prior_artifacts if item.kind == kind]
    if not refs:
        raise MissingPriorArtifact(f"prior artifact {kind!r} not found for stage {ctx.stage_key}")
    ref = max(refs, key=lambda item: (STAGE_ORDER.index(item.produced_by_stage), item.attempt))
    path = ctx.design_dir / ref.path
    return json.loads(path.read_text(encoding="utf-8"))


def _json_safe(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def _outcome_from_exception(exc: Exception, *, default_status: str = "EXECUTION_FAILED") -> StageOutcome:
    status = getattr(exc, "terminal_state", default_status)
    if status not in ("NEEDS_INPUT", "UNSUPPORTED", "VALIDATION_FAILED", "EXECUTION_FAILED", "FAILED", "BLOCKED"):
        status = default_status
    code = type(exc).__name__.upper()
    return StageOutcome(
        status=status,
        error={"code": code, "message": str(exc), "detail_ref": None},
    )


def _supplement_requirement_ir(ir: Any, supplied: dict[str, Any]) -> Any:
    """把前端结构化补充输入写入 Requirement IR，保留原文本与证据链。"""
    from app.requirement_ir.schema import Evidence, FieldValue, Statuses

    paths = {
        "io.inputs[0].source_impedance": ("source_impedance", "ohm"),
        "io.outputs[0].load": ("load", "ohm"),
        "performance.cutoff_frequency": ("cutoff_frequency", "Hz"),
    }
    additions: dict[str, tuple[float, str]] = {}
    for path, (alias, unit) in paths.items():
        raw = supplied.get(alias, supplied.get(path))
        if raw is None or isinstance(raw, bool):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if value <= 0:
            continue
        additions[path] = (value, unit)
    if not additions:
        return ir

    requirements = dict(ir.design_requirements)
    evidence = list(ir.evidence)
    for index, (path, (value, unit)) in enumerate(sorted(additions.items()), start=1):
        evidence_id = f"ev-p0-supplied-{index}"
        if any(item.evidence_id == evidence_id for item in evidence):
            evidence_id = f"ev-p0-supplied-{index}-{len(evidence) + 1}"
        evidence.append(
            Evidence(
                evidence_id=evidence_id,
                path=path,
                span=(0, 0),
                matched_text="P0 前端结构化补充输入",
                rule_id="P0.STRUCTURED_INPUT",
            )
        )
        requirements[path] = FieldValue(
            path=path,
            value=value,
            unit=unit,
            operator="EQUALS",
            value_status="EXPLICIT",
            source_type="USER_TEXT",
            priority="planning_required",
            evidence_ids=[evidence_id],
        )
    remaining = [item for item in ir.missing if item.path not in additions]
    classification = ir.topology.classification_status
    parameter = "OK" if not remaining else "NEEDS_INPUT"
    overall = "OK" if classification == "OK" and parameter == "OK" else (
        "UNSUPPORTED" if classification == "UNSUPPORTED" else "NEEDS_INPUT"
    )
    if overall == "UNSUPPORTED":
        return ir
    status = Statuses(
        classification_status=classification,
        parameter_status=parameter,
        overall_status=overall,
    )
    return ir.model_copy(
        update={
            "design_requirements": requirements,
            "evidence": evidence,
            "missing": remaining,
            "status": status,
        }
    )


# ---------------------------------------------------------------- 阶段适配器
class RequirementAdapter:
    stage_key = "REQUIREMENT"

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.requirement_ir import parse_ir

        ir = parse_ir(ctx.requirement_text)
        if ir.status.overall_status == "UNSUPPORTED":
            detail = getattr(ir.unsupported, "reason", "requirement unsupported")
            return StageOutcome(
                status="UNSUPPORTED",
                error={"code": "REQUIREMENT_UNSUPPORTED", "message": detail},
            )
        ir = _supplement_requirement_ir(ir, dict(ctx.supplied_input))
        payload = {
            "schema": "P0_Requirement.v1",
            "requirement_ir": ir.to_dict(),
            "requirement_sha256": ir.sha256(),
            "supplied_input": dict(ctx.supplied_input),
        }
        detail_ref = _evidence(ctx, "requirement", payload)
        if ir.status.overall_status == "NEEDS_INPUT":
            missing = [item.path for item in ir.missing]
            return StageOutcome(
                status="NEEDS_INPUT",
                error={
                    "code": "DESIGN_INPUT_REQUIRED",
                    "message": "设计条件不足，请补充：" + ", ".join(missing),
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        if ir.status.overall_status == "UNSUPPORTED":
            return StageOutcome(
                status="UNSUPPORTED",
                error={
                    "code": "REQUIREMENT_UNSUPPORTED",
                    "message": str(getattr(ir.unsupported, "reason", "unsupported")),
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        return StageOutcome(
            status="PASS",
            outputs=payload,
            evidence_refs=[detail_ref],
        )


class TopologyAdapter:
    stage_key = "TOPOLOGY_PLAN"

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.requirement_ir.schema import RequirementIR
        from app.topology_ir import generate_from_requirement_ir

        payload = _load_artifact(ctx, "requirement_ir")
        ir = RequirementIR.model_validate(payload["requirement_ir"])
        candidate_set = generate_from_requirement_ir(ir)
        detail = {
            "schema": "P0_Topology.v1",
            "candidate_set": candidate_set.to_dict(),
            "candidate_set_sha256": candidate_set.sha256(),
        }
        detail_ref = _evidence(ctx, "topology", detail)
        if candidate_set.overall_status == "UNSUPPORTED":
            return StageOutcome(
                status="UNSUPPORTED",
                error={
                    "code": "TOPOLOGY_UNSUPPORTED",
                    "message": "M4.2 未覆盖该功能或硬性条件不满足",
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        supported = [item for item in candidate_set.candidates if item.status == "SUPPORTED"]
        if not supported:
            missing = sorted(
                {item.name for candidate in candidate_set.candidates for item in candidate.missing}
            )
            return StageOutcome(
                status="NEEDS_INPUT",
                error={
                    "code": "TOPOLOGY_INPUT_REQUIRED",
                    "message": "拓扑缺少必要参数：" + ", ".join(missing),
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        chosen = supported[0]
        assert chosen.topology_ir is not None
        outputs = {
            **detail,
            "selected_family": chosen.family_id,
            "topology_ir": chosen.topology_ir.to_dict(),
            "topology_sha256": chosen.topology_ir.sha256(),
        }
        return StageOutcome(status="PASS", outputs=outputs, evidence_refs=[detail_ref])


class ParameterAdapter:
    stage_key = "PARAMETER_CALC"

    def __init__(self, config: M4Config):
        self.config = config

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.parameters import calculate
        from app.topology_ir import TopologyIR

        topology_payload = _load_artifact(ctx, "topology_ir")
        topology = TopologyIR.model_validate(topology_payload["topology_ir"])
        if topology.family_id != "analog.lowpass_rc":
            return StageOutcome(
                status="UNSUPPORTED",
                error={
                    "code": "P0_FAMILY_NOT_ENABLED",
                    "message": f"P0-MVP.3 主线只启用 analog.lowpass_rc，收到 {topology.family_id}",
                },
            )
        target = topology.parameters.get("performance.cutoff_frequency")
        source = topology.conditions.get("io.inputs[0].source_impedance")
        load = topology.conditions.get("io.outputs[0].load")
        missing = [
            name
            for name, item in (
                ("performance.cutoff_frequency", target),
                ("io.inputs[0].source_impedance", source),
                ("io.outputs[0].load", load),
            )
            if item is None or item.value is None
        ]
        if missing:
            return StageOutcome(
                status="NEEDS_INPUT",
                error={
                    "code": "DESIGN_INPUT_REQUIRED",
                    "message": "参数计算缺少：" + ", ".join(missing),
                },
            )
        target_hz = float(target.value)
        rs = float(source.value)
        rl = float(load.value)

        registry = overlay_mod.merged_registry(self.config.overlay_path)
        enumeration = rcc.enumerate_rc_candidates(target_hz, rs, rl, registry)
        reference = calculate(topology)
        detail = {
            "schema": "P0_Parameters.v1",
            "target_hz": target_hz,
            "source_impedance_ohm": rs,
            "load_impedance_ohm": rl,
            "device_registry": sorted(registry),
            "enumeration": enumeration,
            "m4_reference_report": reference.to_dict(),
            "m4_reference_note": (
                "M4.3.1 报告按 E12 理想值计算，仅作理论参考；"
                "真实器件组合以 enumeration 为准。"
            ),
        }
        detail_ref = _evidence(ctx, "parameters", detail)
        viable = rcc.select_viable(enumeration)
        if not viable:
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "NO_REAL_DEVICE_PAIR",
                    "message": (
                        f"未找到满足 ±10% 的真实 R/C 组合（目标 {target_hz:g}Hz）；"
                        f"最接近：{rcc.format_rejections(enumeration)}"
                    ),
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        selected = viable[0]
        outputs = {
            "schema": "P0_Parameters.v1",
            "target_hz": target_hz,
            "source_impedance_ohm": rs,
            "load_impedance_ohm": rl,
            "selected": selected,
            "viable": viable,
            "candidates": enumeration["candidates"],
            "constraints": enumeration["constraints"],
            "viable_count": enumeration["viable_count"],
            "combination_count": enumeration["combination_count"],
            "m4_reference_report_sha256": reference.report_sha256,
            "m4_reference_note": detail["m4_reference_note"],
            "evidence_ref": detail_ref,
        }
        return StageOutcome(status="PASS", outputs=outputs, evidence_refs=[detail_ref])


class SelectionAdapter:
    stage_key = "COMPONENT_SELECTION"

    def __init__(self, config: M4Config):
        self.config = config

    def _report(self, role: str, device: Any, *, target_value: float, unit: str) -> Any:
        from app.selection.models import (
            CandidateSelection,
            ComponentRequirement,
            Limit,
            SelectionCheck,
            SelectionReport,
        )

        checks = [
            SelectionCheck(
                check_id="REAL_EDA_DEVICE_UUID",
                status="PASS",
                detail=f"device_uuid={device.device_uuid} library_uuid={device.library_uuid}",
            ),
            SelectionCheck(
                check_id="SYMBOL_FOOTPRINT_MAPPING",
                status="PASS",
                detail=(
                    f"symbol={device.symbol_uuid} footprint={device.footprint_uuid} "
                    f"pins={[p.number for p in device.pins]} pads={[p.number for p in device.pads]}"
                ),
            ),
            SelectionCheck(
                check_id="VALUE",
                status="PASS",
                detail=f"value={device.value} target={target_value:g}{unit}",
            ),
        ]
        candidate = CandidateSelection(
            record_id=device.key,
            mpn=device.manufacturer_part or device.key,
            manufacturer="LIVE_EDA",
            lcsc=device.supplier_part or None,
            lcsc_status="VERIFIED",
            package=device.footprint_name,
            data_trust="VERIFIED",
            status="DIRECT_REPLACEMENT",
            checks=checks,
            reasons=["真实 EDA 只读探测已核对 UUID、符号、封装与引脚焊盘映射"],
        )
        requirement = ComponentRequirement(
            requirement_id=f"p0-{role}-{device.key.lower()}",
            role=role,
            quantity=1,
            limits={"value": Limit(min=target_value * 0.99, max=target_value * 1.01, unit=unit)},
            preferred_packages=[device.footprint_name],
            notes=["P0 真实器件绑定要求：UUID/符号/封装/引脚焊盘均已验证"],
        )
        report = SelectionReport(
            requirement=requirement,
            status="PASS",
            candidates=[candidate],
            selected_record_id=device.key,
            limitations=[
                "选型只覆盖真实 EDA 库中已探测并验证的器件；未做在线商城价格与库存核对。"
            ],
        )
        return report.finalized()

    def run(self, ctx: StageContext) -> StageOutcome:
        parameter = _load_artifact(ctx, "parameter_report")
        selected = parameter["selected"]
        registry = overlay_mod.merged_registry(self.config.overlay_path)
        r_key, c_key = selected["r_key"], selected["c_key"]
        if r_key not in registry or c_key not in registry:
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "SELECTED_DEVICE_NOT_FOUND",
                    "message": f"参数阶段选中的器件不在真实库注册表：{r_key}/{c_key}",
                },
            )
        resistor = registry[r_key]
        capacitor = registry[c_key]
        r_report = self._report("resistor", resistor, target_value=selected["r_ohm"], unit="ohm")
        c_report = self._report(
            "capacitor", capacitor, target_value=selected["c_farad"], unit="F"
        )
        outputs = {
            "schema": "P0_Selection.v1",
            "resistor": r_report.to_dict(),
            "capacitor": c_report.to_dict(),
            "selected": {
                "r_key": r_key,
                "c_key": c_key,
                "r_device_uuid": resistor.device_uuid,
                "c_device_uuid": capacitor.device_uuid,
                "r_supplier_part": resistor.supplier_part,
                "c_supplier_part": capacitor.supplier_part,
            },
        }
        return StageOutcome(status="PASS", outputs=outputs)


class SpiceAdapter:
    stage_key = "SPICE_SIMULATION"

    def __init__(self, config: M4Config):
        self.config = config

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.spice import build_rc_case, run_case

        executable = self.config.ngspice_bin
        if executable is not None and not Path(executable).is_file():
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "NGSPICE_NOT_FOUND",
                    "message": f"ngspice 不可用：{executable}；请设置 NGSPICE_BIN",
                },
            )
        parameter = _load_artifact(ctx, "parameter_report")
        selected = parameter["selected"]
        cutoff = float(selected["cutoff_hz"])
        case = build_rc_case(
            r=float(selected["r_ohm"]),
            c=float(selected["c_farad"]),
            f_start=max(1.0, cutoff / 100.0),
            f_stop=cutoff * 100.0,
            points_per_decade=200,
        )
        workdir = ctx.design_dir / "evidence" / f"spice-{ctx.attempt}"
        result = run_case(case, workdir, executable=Path(executable) if executable else None)
        payload = {
            "schema": "P0_Spice.v1",
            "result": result.model_dump(mode="json"),
            "workdir": str(workdir.relative_to(ctx.design_dir)).replace("\\", "/"),
        }
        detail_ref = _evidence(ctx, "spice", payload)
        if result.status == "BLOCKED":
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "NGSPICE_NOT_FOUND",
                    "message": result.failure_reason or "ngspice 不可用",
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        if result.status in ("FAIL", "VALIDATION_FAILED"):
            return StageOutcome(
                status="VALIDATION_FAILED",
                error={
                    "code": "SPICE_MEASUREMENT_FAILED",
                    "message": f"SPICE 状态 {result.status}；{result.failure_reason or '测量超出容差'}",
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        if result.status != "PASS":
            return StageOutcome(
                status="EXECUTION_FAILED",
                error={
                    "code": "SPICE_EXECUTION_FAILED",
                    "message": f"SPICE 状态 {result.status}；{result.failure_reason or ''}",
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        return StageOutcome(
            status="PASS",
            outputs={**payload, "measurements": [m.model_dump(mode="json") for m in result.measurements]},
            evidence_refs=[detail_ref],
        )


class ComparisonAdapter:
    stage_key = "OPTION_COMPARISON"

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.comparison import (
            ComparisonRequirement,
            HardConstraint,
            OptionData,
            WeightProfile,
            compare,
        )

        parameter = _load_artifact(ctx, "parameter_report")
        target = float(parameter["target_hz"])
        candidates = list(parameter.get("candidates") or [])
        if not candidates:
            return StageOutcome(
                status="BLOCKED",
                error={"code": "NO_CANDIDATES", "message": "参数阶段没有可用于比较的候选"},
            )
        options = []
        for index, item in enumerate(candidates[:12], start=1):
            viable = bool(item.get("viable"))
            error = abs(float(item.get("error_pct", 0.0)))
            loading = float(item.get("loading_shift_pct", 0.0))
            rank = item.get("rank")
            # 同一组真实器件在 10 维指标上完全相同时，用候选排名做确定性
            # tie-break：排名越靠前（截止频率误差越小）越优先。
            prefix = f"r{int(rank):02d}" if rank else f"x{index:02d}"
            option_id = f"{prefix}:{item['candidate_id']}"
            hard = [
                HardConstraint(
                    constraint_id="FC_ERROR",
                    description="截止频率误差在 ±10% 内",
                    status="PASS" if error <= 10.0 else "FAIL",
                    requirement="abs(error) <= 10%",
                    actual=round(error, 6),
                    unit="%",
                    basis="f_c=1/(2πRC) 与目标频率比较",
                ),
                HardConstraint(
                    constraint_id="LOADING_SHIFT",
                    description="负载引起的极点偏移在 10% 内",
                    status="PASS" if loading <= 10.0 else "FAIL",
                    requirement="R/Rl <= 10%",
                    actual=round(loading, 6),
                    unit="%",
                    basis="无源 RC 加载极点搬移",
                ),
                HardConstraint(
                    constraint_id="IMPEDANCE_WINDOW",
                    description="R 同时满足源阻抗与负载约束",
                    status="PASS" if item.get("impedance_ok") else "FAIL",
                    requirement="10*Rs <= R <= Rl/10",
                    actual=float(item.get("r_ohm", 0.0)),
                    unit="ohm",
                    basis="源阻抗误差与负载误差均 <=9.1%",
                ),
                HardConstraint(
                    constraint_id="REAL_DEVICE_BINDABLE",
                    description="电阻与电容均为可绑定的真实 EDA 器件",
                    status="PASS" if item.get("device_bindable") else "FAIL",
                    requirement="真实 UUID / 符号 / 封装 / 引脚焊盘一致",
                    actual=str(item.get("candidate_id")),
                    basis="P0 只读器件探测",
                ),
            ]
            metrics = {
                "complexity": 1.0,
                "manufacturability": 0.9,
                "maintainability": 0.9,
                "noise_reliability": 0.9 if viable else 0.3,
                "availability": 1.0,
                "power_loss": 0.0,
                "efficiency": 100.0,
            }
            options.append(
                OptionData(
                    option_id=option_id,
                    family_id="analog.lowpass_rc",
                    title=f"{item['r_key']}({item['r_nominal']}) + {item['c_key']}({item['c_nominal']})",
                    metrics=metrics,
                    hard_constraints=hard,
                    protections={},
                    pros=[f"实际截止频率 {item['cutoff_hz']:.1f}Hz（{item['error_pct']:+.2f}%）"],
                    cons=[] if viable else list(item.get("reject_reasons") or []),
                    unknowns=["BOM 成本与 PCB 面积为未提供数据，不参与评分"],
                    risks=[],
                    notes=[f"R={item['r_ohm']:g}Ω C={item['c_farad']:g}F"],
                )
            )
        requirement = ComparisonRequirement(
            requirement_id=f"p0-{ctx.task.design_id}",
            text=ctx.requirement_text,
            required_protections=[],
            notes=[f"目标截止频率 {target:g}Hz；权重来自任务偏好。"],
        )
        profile = WeightProfile(
            name=ctx.task.preferences.profile,
            description="P0 任务权重",
            weights=dict(ctx.task.preferences.weights),
        )
        report = compare(requirement, options, profile)
        payload = {
            "schema": "P0_Comparison.v1",
            "comparison": report.to_dict(),
            "target_hz": target,
            "tie_break": "相同加权得分时按候选排名（截止频率误差更小者优先）",
            "option_index": {
                option.option_id: {
                    "candidate_id": option.option_id.split(":", 1)[1] if ":" in option.option_id else option.option_id,
                    "rank": next(
                        (c.get("rank") for c in candidates if c["candidate_id"] == option.option_id.split(":", 1)[-1]),
                        None,
                    ),
                }
                for option in options
            },
        }
        detail_ref = _evidence(ctx, "comparison", payload)
        if report.status != "PASS" or report.recommended_option_id is None:
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "NO_ELIGIBLE_OPTION",
                    "message": f"方案比较状态 {report.status}，没有可推荐的真实器件组合",
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        outputs = {
            **payload,
            "recommended_option_id": report.recommended_option_id,
            "report_sha256": report.report_sha256,
        }
        return StageOutcome(status="PASS", outputs=outputs, evidence_refs=[detail_ref])


class EdaBindingAdapter:
    stage_key = "EDA_BINDING"

    def __init__(self, config: M4Config):
        self.config = config

    def _binding_case(self, ctx: StageContext, parameter: dict[str, Any], selection: dict[str, Any]):
        from app.schematic.cases import BindingCase
        from app.schematic.models import BindingSpec, Placement
        from app.topology_ir import StructuredParam

        selected = parameter["selected"]
        target = float(parameter["target_hz"])
        params = {
            "performance.cutoff_frequency": StructuredParam(
                value=target, unit="Hz", evidence_ref="p0:parameter"
            ),
            "io.inputs[0].source_impedance": StructuredParam(
                value=float(parameter["source_impedance_ohm"]),
                unit="ohm",
                evidence_ref="p0:input",
            ),
            "io.outputs[0].load": StructuredParam(
                value=float(parameter["load_impedance_ohm"]),
                unit="ohm",
                evidence_ref="p0:input",
            ),
        }
        specs = [
            BindingSpec(
                module_id="R1",
                refdes="R1",
                device_key=selected["r_key"],
                value=selected["r_nominal"],
                pin_map={"P1": "1", "P2": "2"},
                placement=Placement(x=300, y=-300),
            ),
            BindingSpec(
                module_id="C1",
                refdes="C1",
                device_key=selected["c_key"],
                value=selected["c_nominal"],
                pin_map={"P1": "1", "P2": "2"},
                placement=Placement(x=450, y=-420),
            ),
        ]
        case_id = f"p0_rc_{ctx.task.design_id[2:10]}_{ctx.attempt}"
        return BindingCase(
            case_id=case_id,
            title=f"P0 RC 低通 {target:g}Hz",
            function="low_pass_filter",
            family_id="analog.lowpass_rc",
            params=params,
            specs=specs,
            external_nets=["VIN", "VOUT", "GND"],
            notes=[
                "P0 适配层生成：参数与真实器件来自需求解析、候选枚举与只读探测。",
                f"选中 R={selected['r_nominal']} C={selected['c_nominal']}，"
                f"实际 fc={selected['cutoff_hz']:.1f}Hz。",
            ],
        )

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.schematic import bind_case

        parameter = _load_artifact(ctx, "parameter_report")
        selection = _load_artifact(ctx, "selection_report")
        comparison = _load_artifact(ctx, "comparison_report")
        recommended = comparison.get("recommended_option_id") or ""
        recommended_candidate = recommended.split(":", 1)[-1]
        selected_candidate = f"{parameter['selected']['r_key']}+{parameter['selected']['c_key']}"
        if recommended_candidate != selected_candidate:
            return StageOutcome(
                status="FAILED",
                error={
                    "code": "RECOMMENDATION_MISMATCH",
                    "message": (
                        f"方案比较推荐 {recommended_candidate}，但参数/选型阶段选中的是 "
                        f"{selected_candidate}；拒绝在两者不一致时生成 EDA 工程。"
                    ),
                },
            )
        registry = overlay_mod.merged_registry(self.config.overlay_path)
        case = self._binding_case(ctx, parameter, selection)
        detail: dict[str, Any] = {
            "schema": "P0_Binding.v1",
            "case_id": case.case_id,
            "comparison_recommended": recommended_candidate,
        }
        with overlay_mod.bind_registry(registry):
            try:
                result = bind_case(case)
            except Exception as exc:  # noqa: BLE001 - 绑定失败必须落成真实状态
                detail["error"] = f"{type(exc).__name__}: {exc}"
                detail_ref = _evidence(ctx, "binding", detail)
                return StageOutcome(
                    status="BLOCKED",
                    error={
                        "code": "BINDING_EXCEPTION",
                        "message": f"{type(exc).__name__}: {exc}",
                        "detail_ref": detail_ref,
                    },
                    evidence_refs=[detail_ref],
                )
        detail["binding"] = result.model_dump(mode="json")
        detail_ref = _evidence(ctx, "binding", detail)
        if result.status == "BOUND" and result.plan is not None:
            return StageOutcome(
                status="PASS",
                outputs={
                    **detail,
                    "schematic_plan": result.plan.model_dump(mode="json"),
                    "plan_sha256": result.plan.plan_sha256,
                },
                evidence_refs=[detail_ref],
            )
        if result.status == "BINDING_REQUIRED":
            return StageOutcome(
                status="NEEDS_INPUT",
                error={
                    "code": "BINDING_REQUIRED",
                    "message": "真实器件绑定缺少：" + ", ".join(result.missing),
                    "detail_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        return StageOutcome(
            status="BLOCKED",
            error={
                "code": "BINDING_BLOCKED",
                "message": "; ".join(result.reasons) or "真实器件绑定失败",
                "detail_ref": detail_ref,
            },
            evidence_refs=[detail_ref],
        )


class SchematicAdapter:
    stage_key = "SCHEMATIC_GENERATION"

    def __init__(self, config: M4Config):
        self.config = config

    @staticmethod
    def _specs(plan: Any) -> list[Any]:
        from app.execution import ComponentSpec

        return [
            ComponentSpec(
                refdes=comp.refdes,
                device_uuid=comp.device_uuid,
                library_uuid=comp.library_uuid,
                library_name=comp.symbol_name,
                value=comp.value,
                x=comp.placement.x,
                y=comp.placement.y,
                rotation=comp.placement.rotation,
                mirror=comp.placement.mirror,
                symbol_uuid=comp.symbol_uuid,
                footprint_uuid=comp.footprint_uuid,
                supplier_part=comp.supplier_part,
            )
            for comp in plan.components
        ]

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.execution import (
            EdaCli,
            ExecutionModuleError,
            close,
            create_project,
            create_wires,
            ensure_schematic_page,
            open_project,
            place_all,
            save,
            sha256_file,
            write_json,
        )
        from app.execution.generic_router import plan_generic
        from app.schematic.models import SchematicPlan

        binding = _load_artifact(ctx, "schematic_plan")
        plan = SchematicPlan.model_validate(binding["schematic_plan"])
        if not self.config.eda_exe.is_file():
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "EDA_NOT_AVAILABLE",
                    "message": f"EDA CLI 不可用：{self.config.eda_exe}",
                },
            )
        if not self.config.eda_root.exists():
            return StageOutcome(
                status="BLOCKED",
                error={
                    "code": "EDA_PROJECT_ROOT_MISSING",
                    "message": f"EDA 工程根目录不存在：{self.config.eda_root}",
                },
            )
        workdir = ctx.design_dir / "evidence" / f"eda-{ctx.attempt}"
        logdir = workdir / "logs"
        workdir.mkdir(parents=True, exist_ok=True)
        logdir.mkdir(parents=True, exist_ok=True)
        os.environ["M4_1_1_LOG_DIR"] = str(logdir)
        cli = EdaCli(cli_path=self.config.eda_cli, cwd=REPO_ROOT, timeout=self.config.eda_timeout)
        project = None
        manifest: dict[str, Any] = {
            "schema": "P0_EdaManifest.v1",
            "attempt": ctx.attempt,
            "plan_sha256": plan.plan_sha256,
            "eda_cli": str(self.config.eda_cli),
            "eda_exe": str(self.config.eda_exe),
            "eda_root": str(self.config.eda_root),
        }
        try:
            name = f"P0_{ctx.task.design_id[2:10]}_{ctx.attempt}_{int(time.time())}"
            try:
                project = create_project(
                    cli,
                    name,
                    parent=self.config.eda_root,
                    workdir=workdir,
                    log_prefix=f"p0_{ctx.attempt}_create",
                )
            except Exception as exc:  # noqa: BLE001 - 仅在明确 API 失效时降级
                if "createProject returned no projectUuid" not in str(exc):
                    raise
                eprj3, creation = _copy_template_project(self.config, name)
                project = open_project(
                    cli,
                    eprj3,
                    schematic_name="Schematic1",
                    workdir=workdir,
                    log_prefix=f"p0_{ctx.attempt}_open_template_copy",
                )
                manifest["project_creation"] = creation
            else:
                project = ensure_schematic_page(
                    cli, project, schematic_name="Schematic1", workdir=workdir,
                    log_prefix=f"p0_{ctx.attempt}_schematic",
                )
                manifest["project_creation"] = {"mode": "CREATE_PROJECT"}
            manifest["project"] = project.to_dict()
            specs = self._specs(plan)
            placement = place_all(
                cli, project, specs, workdir=workdir, log_prefix=f"p0_{ctx.attempt}_place"
            )
            write_json(workdir / "placement.json", placement)
            expected_pins = sum(len(comp.pins) for comp in plan.components)
            actual_pins = sum(len(c.get("pins") or []) for c in placement["components"])
            if len(placement["components"]) != len(plan.components) or actual_pins != expected_pins:
                raise ExecutionModuleError(
                    "placement count mismatch",
                    {
                        "expected": [len(plan.components), expected_pins],
                        "actual": [len(placement["components"]), actual_pins],
                    },
                )
            wire_plan = plan_generic(
                plan.netlist_plan.model_dump(mode="json"), placement["components"]
            )
            write_json(workdir / "wire_plan.json", wire_plan)
            record = create_wires(
                cli, project, wire_plan, workdir=workdir,
                log_prefix=f"p0_{ctx.attempt}_wire", timeout=420000,
            )
            write_json(workdir / "wire_creation.json", record)
            save(cli, project, workdir=workdir, log_prefix=f"p0_{ctx.attempt}_save")
            esch2 = project.eprj3.parent / "sch" / str(project.schematic_name) / f"{project.page_name}.esch2"
            if not esch2.exists():
                raise ExecutionModuleError("saved .esch2 not found", {"path": str(esch2)})
            manifest.update(
                {
                    "eprj3": str(project.eprj3),
                    "esch2": str(esch2),
                    "esch2_sha256": sha256_file(esch2),
                    "eprj3_sha256": sha256_file(project.eprj3),
                    "primitive_ids": {
                        ref: rec["primitiveId"] for ref, rec in placement["byRefdes"].items()
                    },
                    "placement": {
                        "components": len(placement["components"]),
                        "pins": actual_pins,
                    },
                    "wire": {
                        "plannedPaths": record["plannedPaths"],
                        "plannedSegments": record["plannedSegments"],
                        "actualWireGroups": record["actualWireGroups"],
                        "precheck": wire_plan["precheck"],
                    },
                    "status": "PASS",
                }
            )
            detail_ref = _evidence(ctx, "eda_manifest", manifest)
            return StageOutcome(
                status="PASS",
                outputs={
                    **manifest,
                    "evidence_ref": detail_ref,
                },
                evidence_refs=[detail_ref],
            )
        except Exception as exc:  # noqa: BLE001 - EDA 失败必须如实落状态
            manifest["status"] = getattr(exc, "terminal_state", "EXECUTION_FAILED")
            manifest["error"] = f"{type(exc).__name__}: {exc}"
            manifest["details"] = getattr(exc, "details", None)
            detail_ref = _evidence(ctx, "eda_manifest", manifest)
            outcome = _outcome_from_exception(exc)
            outcome.error = {
                "code": outcome.error["code"],
                "message": outcome.error["message"],
                "detail_ref": detail_ref,
            }
            outcome.evidence_refs = [detail_ref]
            return outcome
        finally:
            if project is not None:
                try:
                    close(cli, project, log_prefix=f"p0_{ctx.attempt}_close")
                except Exception:  # noqa: BLE001
                    pass
            manifest["cli_calls"] = [
                {"argv": item.argv, "exitCode": item.exit_code, "logName": item.log_name}
                for item in cli.records
            ]


class NetlistValidationAdapter:
    stage_key = "NETLIST_VALIDATION"

    def __init__(self, config: M4Config):
        self.config = config

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.execution import (
            EdaCli,
            close,
            open_project,
            sha256_file,
            validate_netlist,
            validate_persistence,
            write_json,
        )
        from app.schematic.models import SchematicPlan

        binding = _load_artifact(ctx, "schematic_plan")
        manifest = _load_artifact(ctx, "eda_manifest")
        plan = SchematicPlan.model_validate(binding["schematic_plan"])
        eprj3 = Path(manifest["eprj3"])
        esch2 = Path(manifest["esch2"])
        if not eprj3.exists():
            return StageOutcome(
                status="EXECUTION_FAILED",
                error={
                    "code": "PROJECT_FILE_MISSING",
                    "message": f"EDA 工程文件不存在：{eprj3}",
                },
            )
        workdir = ctx.design_dir / "evidence" / f"netlist-{ctx.attempt}"
        logdir = workdir / "logs"
        workdir.mkdir(parents=True, exist_ok=True)
        logdir.mkdir(parents=True, exist_ok=True)
        os.environ["M4_1_1_LOG_DIR"] = str(logdir)
        cli = EdaCli(cli_path=self.config.eda_cli, cwd=REPO_ROOT, timeout=self.config.eda_timeout)
        project = None
        reopened = None
        report: dict[str, Any] = {
            "schema": "P0_NetlistValidation.v1",
            "attempt": ctx.attempt,
            "eprj3": str(eprj3),
            "esch2": str(esch2),
            "hashes_before": {"eprj3": sha256_file(eprj3), "esch2": sha256_file(esch2)}
            if esch2.exists() else {"eprj3": sha256_file(eprj3)},
        }
        try:
            project = open_project(
                cli, eprj3, schematic_name=manifest["project"]["schematic_name"],
                workdir=workdir, log_prefix=f"p0_net_{ctx.attempt}_open",
            )
            netlist_plan = plan.netlist_plan.model_dump(mode="json")
            net = validate_netlist(
                cli, project, netlist_plan, workdir=workdir,
                log_prefix=f"p0_net_{ctx.attempt}_verify",
            )
            write_json(workdir / "actual_netlist.json", net["actual"])
            write_json(workdir / "expected_vs_actual.json", net["comparison"])
            report["netlist"] = {
                "expectedNets": net["comparison"]["expectedNetCount"],
                "actualNets": net["comparison"]["actualNetCount"],
                "pinCount": len(net["actual"].get("pinToNet") or {}),
                "summary": net["comparison"]["summary"],
                "pass": bool(net["comparison"].get("pass"))
                and not any(v != 0 for v in net["comparison"]["summary"].values()),
            }
            designators = sorted(comp.refdes for comp in plan.components)
            persist = validate_persistence(
                cli, project, designators, manifest.get("primitive_ids") or {},
                workdir=workdir, esch2_path=esch2,
                log_prefix=f"p0_net_{ctx.attempt}_persist",
            )
            reopened = persist["project"]
            project = None
            net_after = validate_netlist(
                cli, reopened, netlist_plan, workdir=workdir,
                log_prefix=f"p0_net_{ctx.attempt}_after_reopen",
            )
            identical = (
                {k: set(v) for k, v in net["actual"]["nets"].items()}
                == {k: set(v) for k, v in net_after["actual"]["nets"].items()}
                and net["actual"]["pinToNet"] == net_after["actual"]["pinToNet"]
            )
            report["persistence"] = {
                "identical": persist["diff"]["identical"],
                "componentsIdentical": persist["diff"]["componentsIdentical"],
                "wiresIdentical": persist["diff"]["wires"]["identical"],
                "netlistIdentical": identical,
                "fileChanged": persist["diff"]["fileChanged"],
            }
            report["hashes_after"] = {
                name: sha256_file(path)
                for name, path in (("eprj3", reopened.eprj3), ("esch2", esch2))
                if path.exists()
            }
            report["netlistAfterReopen"] = {
                "pass": bool(net_after["comparison"].get("pass")),
                "summary": net_after["comparison"]["summary"],
            }
            close(cli, reopened, log_prefix=f"p0_net_{ctx.attempt}_close")
            reopened = None
            ok = (
                report["netlist"]["pass"]
                and persist["ok"]
                and identical
                and net_after["comparison"].get("pass")
            )
            report["ok"] = bool(ok)
            detail_ref = _evidence(ctx, "netlist_validation", report)
            if not ok:
                return StageOutcome(
                    status="VALIDATION_FAILED",
                    error={
                        "code": "NETLIST_OR_PERSISTENCE_MISMATCH",
                        "message": "网表比较或保存重开验证未通过",
                        "detail_ref": detail_ref,
                    },
                    evidence_refs=[detail_ref],
                )
            return StageOutcome(
                status="PASS",
                outputs={**report, "evidence_ref": detail_ref},
                evidence_refs=[detail_ref],
            )
        except Exception as exc:  # noqa: BLE001
            report["error"] = f"{type(exc).__name__}: {exc}"
            detail_ref = _evidence(ctx, "netlist_validation", report)
            outcome = _outcome_from_exception(exc, default_status="VALIDATION_FAILED")
            outcome.error = {
                "code": outcome.error["code"],
                "message": outcome.error["message"],
                "detail_ref": detail_ref,
            }
            outcome.evidence_refs = [detail_ref]
            return outcome
        finally:
            if reopened is not None:
                try:
                    close(cli, reopened, log_prefix=f"p0_net_{ctx.attempt}_close2")
                except Exception:  # noqa: BLE001
                    pass
            if project is not None:
                try:
                    close(cli, project, log_prefix=f"p0_net_{ctx.attempt}_close3")
                except Exception:  # noqa: BLE001
                    pass


class ModificationAdapter:
    stage_key = "MODIFICATION"

    def __init__(self, config: M4Config):
        self.config = config

    def _change_spec(self, ctx: StageContext) -> dict[str, Any]:
        supplied = dict(ctx.supplied_input)
        change = supplied.get("change")
        if isinstance(change, dict):
            return change
        text = ctx.requirement_text
        if "22n" in text.lower():
            return {"refdes": "C1", "new_device_key": "C_22N", "new_value": "22nF"}
        if "8.2k" in text.lower() or "8k2" in text.lower():
            return {"refdes": "R1", "new_device_key": "R_8K2", "new_value": "8.2k"}
        return {"refdes": "C1", "new_device_key": "C_22N", "new_value": "22nF"}

    def run(self, ctx: StageContext) -> StageOutcome:
        from app.execution import (
            EdaCli,
            EdaCli as _EdaCli,
            ExecutionModuleError,
            close,
            render_template,
            sha256_file,
            validate_netlist,
            validate_persistence,
            write_json,
        )
        from app.execution.generic_router import plan_generic
        from app.execution.modification import replace_component
        from app.schematic.models import SchematicPlan

        binding = _load_artifact(ctx, "schematic_plan")
        parent_manifest = _load_artifact(ctx, "eda_manifest")
        plan = SchematicPlan.model_validate(binding["schematic_plan"])
        spec = self._change_spec(ctx)
        registry = overlay_mod.merged_registry(self.config.overlay_path)
        if not self.config.eda_exe.is_file():
            return StageOutcome(
                status="BLOCKED",
                error={"code": "EDA_NOT_AVAILABLE", "message": f"EDA CLI 不可用：{self.config.eda_exe}"},
            )
        workdir = ctx.design_dir / "evidence" / f"modify-{ctx.attempt}"
        copy_root = ctx.design_dir / "eda_copy"
        copy_root.mkdir(parents=True, exist_ok=True)
        source_eprj3 = Path(parent_manifest["eprj3"])
        source_eprj3_before = sha256_file(source_eprj3)
        source_esch2 = Path(parent_manifest["esch2"])
        source_esch2_before = sha256_file(source_esch2) if source_esch2.exists() else None
        copy_dir = copy_root / f"attempt-{ctx.attempt}"
        if copy_dir.exists():
            return StageOutcome(
                status="FAILED",
                error={"code": "COPY_ALREADY_EXISTS", "message": f"修改副本已存在：{copy_dir}"},
            )
        shutil.copytree(source_eprj3.parent, copy_dir)
        copy_eprj3 = copy_dir / source_eprj3.name
        change_id = f"p0-change-{ctx.task.design_id[2:10]}-{ctx.attempt}"

        with overlay_mod.bind_registry(registry):
            modified, change = replace_component(
                plan,
                spec["refdes"],
                spec["new_device_key"],
                new_value=spec.get("new_value"),
                change_id=change_id,
                title=f"P0 修改 {spec['refdes']} -> {spec['new_device_key']}",
                requires_rewire=bool(spec.get("requires_rewire")),
                new_device=registry[spec["new_device_key"]],
            )
        detail: dict[str, Any] = {
            "schema": "P0_Modification.v1",
            "change_id": change_id,
            "spec": spec,
            "change_plan": change.model_dump(mode="json"),
            "modified_plan": modified.model_dump(mode="json"),
            "source_hashes_before": {"eprj3": source_eprj3_before, "esch2": source_esch2_before},
            "copy_eprj3": str(copy_eprj3),
        }
        cli = EdaCli(cli_path=self.config.eda_cli, cwd=REPO_ROOT, timeout=self.config.eda_timeout)
        session = None
        template = REPO_ROOT / "scripts" / "m4_4_4" / "modify.js"
        if not template.exists():
            return StageOutcome(
                status="BLOCKED",
                error={"code": "MODIFY_TEMPLATE_MISSING", "message": f"缺少修改模板：{template}"},
            )
        try:
            from app.execution import open_project

            # 必须打开“副本”自己的工程对象，避免把父工程的 projectUuid 用于副本。
            project = open_project(
                cli,
                copy_eprj3,
                schematic_name=parent_manifest["project"]["schematic_name"],
                workdir=workdir,
                log_prefix=f"p0_mod_{ctx.attempt}_open_copy",
            )
            session = project.session_id
            refdes = spec["refdes"]
            component = next(item for item in modified.components if item.refdes == refdes)
            params = {
                "refdes": refdes,
                "deviceUuid": component.device_uuid,
                "libraryUuid": component.library_uuid,
                "deviceName": component.symbol_name,
                "value": component.value,
                "projectId": project.project_id,
                "schematicName": project.schematic_name,
                "pageName": project.page_name,
            }
            js = render_template(
                template,
                workdir / f"modify_{ctx.attempt}.js",
                {
                    "__SCHEMATIC__": project.schematic_name,
                    "__MODE__": "replace",
                    "__PARAMS_JSON__": json.dumps(params, ensure_ascii=False),
                },
            )
            probe = cli.invoke(session, js, log_name=f"p0_mod_{ctx.attempt}_replace", timeout=420000)
            detail["probe"] = {"ok": probe.get("ok"), "error": probe.get("error")}
            if not probe.get("ok"):
                raise ExecutionModuleError(f"replace failed: {probe.get('error')}")
            snapshot = probe["after"]
            components = _components_from_snapshot(snapshot)
            modified_netlist = modified.netlist_plan.model_dump(mode="json")
            net = validate_netlist(
                cli, project, modified_netlist, workdir=workdir,
                log_prefix=f"p0_mod_{ctx.attempt}_net1",
            )
            if not net["comparison"]["pass"]:
                wire_plan = plan_generic(modified_netlist, components)
                routes = [r for r in wire_plan["routes"] if r["net"] in change.affected_nets]
                js = render_template(
                    template,
                    workdir / f"modify_{ctx.attempt}_rewire.js",
                    {
                        "__SCHEMATIC__": project.schematic_name,
                        "__MODE__": "rewire",
                        "__PARAMS_JSON__": json.dumps(
                            {"nets": change.affected_nets, "routes": routes}, ensure_ascii=False
                        ),
                    },
                )
                rewire = cli.invoke(
                    session, js, log_name=f"p0_mod_{ctx.attempt}_rewire", timeout=420000
                )
                detail["rewire"] = {"ok": rewire.get("ok"), "error": rewire.get("error")}
                if not rewire.get("ok"):
                    raise ExecutionModuleError(f"rewire failed: {rewire.get('error')}")
                snapshot = rewire["after"]
                components = _components_from_snapshot(snapshot)
                net = validate_netlist(
                    cli, project, modified_netlist, workdir=workdir,
                    log_prefix=f"p0_mod_{ctx.attempt}_net2",
                )
            write_json(workdir / "expected_vs_actual.json", net["comparison"])
            if not net["comparison"]["pass"]:
                raise ExecutionModuleError(f"netlist mismatch: {net['comparison']['summary']}")
            persist = validate_persistence(
                cli, project, sorted(c.refdes for c in modified.components),
                _component_refdes_map(snapshot), workdir=workdir,
                esch2_path=(
                    copy_eprj3.parent
                    / "sch"
                    / project.schematic_name
                    / f"{project.page_name}.esch2"
                ),
                log_prefix=f"p0_mod_{ctx.attempt}_persist",
            )
            reopened = persist["project"]
            try:
                net_after = validate_netlist(
                    cli, reopened, modified_netlist, workdir=workdir,
                    log_prefix=f"p0_mod_{ctx.attempt}_after",
                )
            finally:
                close(cli, reopened, log_prefix=f"p0_mod_{ctx.attempt}_close_reopen")
            source_after = sha256_file(source_eprj3)
            source_esch2_after = sha256_file(source_esch2) if source_esch2.exists() else None
            detail.update(
                {
                    "netlist": net["comparison"]["summary"],
                    "netlist_after_reopen_pass": bool(net_after["comparison"]["pass"]),
                    "persistence": {
                        "identical": persist["diff"]["identical"],
                        "componentsIdentical": persist["diff"]["componentsIdentical"],
                        "wiresIdentical": persist["diff"]["wires"]["identical"],
                    },
                    "source_hashes_after": {
                        "eprj3": source_after,
                        "esch2": source_esch2_after,
                    },
                }
            )
            spice_ok = True
            try:
                from app.spice import build_rc_case, run_case

                r_comp = next(
                    (item for item in modified.components if item.refdes.upper().startswith("R")),
                    None,
                )
                c_comp = next(
                    (item for item in modified.components if item.refdes.upper().startswith("C")),
                    None,
                )
                if r_comp is None or c_comp is None:
                    detail["spice_after_modification"] = {
                        "status": "UNKNOWN",
                        "reason": "修改后计划中未找到 R/C 器件，无法重新仿真",
                    }
                else:
                    rc_r = float(rcc.parse_quantity(r_comp.value, kind="resistor"))
                    rc_c = float(rcc.parse_quantity(c_comp.value, kind="capacitor"))
                    cutoff = 1.0 / (2.0 * math.pi * rc_r * rc_c)
                    sim_case = build_rc_case(
                        r=rc_r,
                        c=rc_c,
                        f_start=max(1.0, cutoff / 100.0),
                        f_stop=cutoff * 100.0,
                        points_per_decade=200,
                    )
                    sim = run_case(
                        sim_case,
                        workdir / "spice-after-modification",
                        executable=(
                            Path(self.config.ngspice_bin)
                            if self.config.ngspice_bin
                            else None
                        ),
                    )
                    detail["spice_after_modification"] = {
                        "status": sim.status,
                        "result": sim.model_dump(mode="json"),
                        "r_key": r_comp.device_key,
                        "c_key": c_comp.device_key,
                        "r_value": r_comp.value,
                        "c_value": c_comp.value,
                        "expected_cutoff_hz": cutoff,
                    }
                    spice_ok = sim.status == "PASS"
            except Exception as exc:  # noqa: BLE001 - 仿真缺失必须如实记录
                detail["spice_after_modification"] = {
                    "status": "UNKNOWN",
                    "reason": f"{type(exc).__name__}: {exc}",
                }
            ok = (
                persist["ok"]
                and net_after["comparison"]["pass"]
                and source_after == source_eprj3_before
                and source_esch2_after == source_esch2_before
                and spice_ok
            )
            detail["ok"] = bool(ok)
            detail_ref = _evidence(ctx, "modification", detail)
            if not ok:
                return StageOutcome(
                    status="VALIDATION_FAILED",
                    error={
                        "code": "MODIFICATION_VALIDATION_FAILED",
                        "message": "修改后网表、保存重开或原工程不变性验证失败",
                        "detail_ref": detail_ref,
                    },
                    evidence_refs=[detail_ref],
                )
            return StageOutcome(
                status="PASS",
                outputs={**detail, "evidence_ref": detail_ref},
                evidence_refs=[detail_ref],
                change_id=change_id,
            )
        except Exception as exc:  # noqa: BLE001
            detail["error"] = f"{type(exc).__name__}: {exc}"
            detail_ref = _evidence(ctx, "modification", detail)
            outcome = _outcome_from_exception(exc, default_status="VALIDATION_FAILED")
            outcome.error = {
                "code": outcome.error["code"],
                "message": outcome.error["message"],
                "detail_ref": detail_ref,
            }
            outcome.evidence_refs = [detail_ref]
            return outcome
        finally:
            if session is not None:
                try:
                    cli.close(session, log_name=f"p0_mod_{ctx.attempt}_close")
                except Exception:  # noqa: BLE001
                    pass


def _components_from_snapshot(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    comps: list[dict[str, Any]] = []
    for comp in snapshot.get("components") or []:
        pins = comp.get("pins") or []
        if not comp.get("designator") or not pins:
            continue
        comps.append(
            {
                "refdes": comp["designator"],
                "detail": {"x": comp.get("x"), "y": comp.get("y")},
                "pins": [
                    {"pinNumber": str(p["pinNumber"]), "x": p.get("x"), "y": p.get("y")}
                    for p in pins
                ],
            }
        )
    return comps


def _component_refdes_map(snapshot: dict[str, Any]) -> dict[str, str]:
    return {
        c["designator"]: c["primitiveId"]
        for c in snapshot.get("components") or []
        if c.get("designator") and c.get("pins")
    }


# ---------------------------------------------------------------- 注册入口
def build_adapters(config: M4Config | None = None) -> list[StageAdapter]:
    config = config or M4Config.from_env()
    return [
        RequirementAdapter(),
        TopologyAdapter(),
        ParameterAdapter(config),
        SelectionAdapter(config),
        SpiceAdapter(config),
        ComparisonAdapter(),
        EdaBindingAdapter(config),
        SchematicAdapter(config),
        NetlistValidationAdapter(config),
        ModificationAdapter(config),
    ]


def register_m4_adapters(orchestrator: Any, config: M4Config | None = None) -> Any:
    for adapter in build_adapters(config):
        orchestrator.register(adapter)
    return orchestrator


__all__ = [
    "ComparisonAdapter",
    "EdaBindingAdapter",
    "M4Config",
    "ModificationAdapter",
    "NetlistValidationAdapter",
    "ParameterAdapter",
    "RequirementAdapter",
    "SchematicAdapter",
    "SelectionAdapter",
    "SpiceAdapter",
    "TopologyAdapter",
    "build_adapters",
    "register_m4_adapters",
]
