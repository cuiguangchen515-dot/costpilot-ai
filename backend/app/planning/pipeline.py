"""S0–S3 编排、确定性落盘与回放校验。

产物中的 requirement.json / components.json / netlist_plan.json /
validation_report.json / plan_index.json 不含时间戳，同一输入可字节级复现。
run_manifest.json 单独记录运行环境与时间，不参与计划等价比较。
"""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .checker import LIMITATIONS, plan_sha256, validate_plan
from .library import CATALOG_PATH, LibraryCatalog, load_catalog
from .models import (
    CheckResult,
    ComponentPlan,
    NetlistPlan,
    Requirement,
    ValidationReport,
    ValidationSummary,
)
from .netlist import build_netlist
from .requirement_parser import normalize_text, parse_requirement
from .selector import select_components

ARTIFACTS = ("requirement.json", "components.json", "netlist_plan.json", "validation_report.json", "plan_index.json")


@dataclass
class PipelineResult:
    input_text: str
    input_sha256: str
    catalog_sha256: str
    requirement: Requirement
    report: ValidationReport
    component_plan: ComponentPlan | None = None
    netlist_plan: NetlistPlan | None = None
    artifacts: dict[str, str] = field(default_factory=dict)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _dump(model) -> str:
    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"


def _needs_review_report(req: Requirement, req_sha: str) -> ValidationReport:
    checks = [
        CheckResult(
            check_id="P0.requirement_ready",
            title="需求无未决问题",
            status="FAIL",
            detail="open_questions=" + json.dumps(req.open_questions, ensure_ascii=False),
            evidence=[f"status={req.status}"],
        )
    ]
    return ValidationReport(
        verdict="NEEDS_REVIEW",
        checks=checks,
        summary=ValidationSummary(
            checks_total=1,
            checks_passed=0,
            checks_failed=1,
            checks_warned=0,
            pins_total=0,
            pins_assigned=0,
            pins_no_connect=0,
            pins_floating=0,
            nets_total=0,
            nets_singleton=0,
            pins_in_multiple_nets=0,
        ),
        expected_netlist_sha256=req_sha,
        plan_sha256=req_sha,
        limitations=LIMITATIONS,
    )


def generate_plan(input_text: str, catalog: LibraryCatalog | None = None) -> PipelineResult:
    catalog = catalog or load_catalog()
    normalized = normalize_text(input_text)
    input_sha = _sha256_text(normalized)
    catalog_dict = catalog.model_dump(mode="json")
    catalog_sha = catalog.file_sha256 or _sha256_text(
        json.dumps(catalog_dict, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    )

    req = parse_requirement(normalized)
    if req.open_questions:
        return PipelineResult(
            input_text=normalized,
            input_sha256=input_sha,
            catalog_sha256=catalog_sha,
            requirement=req,
            report=_needs_review_report(req, input_sha),
        )

    comp_plan = select_components(req, catalog)
    netlist = build_netlist(req, comp_plan)
    report = validate_plan(req, comp_plan, netlist, catalog)
    return PipelineResult(
        input_text=normalized,
        input_sha256=input_sha,
        catalog_sha256=catalog_sha,
        requirement=req,
        component_plan=comp_plan,
        netlist_plan=netlist,
        report=report,
    )


def _payloads(result: PipelineResult) -> dict[str, str]:
    payloads = {"requirement.json": _dump(result.requirement)}
    if result.component_plan is not None:
        payloads["components.json"] = _dump(result.component_plan)
    if result.netlist_plan is not None:
        payloads["netlist_plan.json"] = _dump(result.netlist_plan)
    payloads["validation_report.json"] = _dump(result.report)

    index = {
        "schema_version": result.requirement.schema_version,
        "input_text": result.input_text,
        "input_sha256": result.input_sha256,
        "catalog_sha256": result.catalog_sha256,
        "verdict": result.report.verdict,
        "plan_sha256": result.report.plan_sha256,
        "expected_netlist_sha256": result.report.expected_netlist_sha256,
        "artifacts": {
            name: _sha256_text(data)
            for name, data in payloads.items()
        },
        "summary": result.report.summary.model_dump(mode="json"),
    }
    payloads["plan_index.json"] = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
    return payloads


def write_artifacts(result: PipelineResult, out_dir: Path | str) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    payloads = _payloads(result)
    for name, data in payloads.items():
        (out / name).write_text(data, encoding="utf-8", newline="\n")
    result.artifacts = {name: str(out / name) for name in payloads}
    return {name: _sha256_text(data) for name, data in payloads.items()}


def write_manifest(
    result: PipelineResult,
    out_dir: Path | str,
    *,
    input_path: str,
    catalog_path: Path | str = CATALOG_PATH,
    argv: list[str] | None = None,
) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_path": input_path,
        "input_sha256": result.input_sha256,
        "catalog_path": str(catalog_path),
        "catalog_sha256": result.catalog_sha256,
        "argv": argv if argv is not None else sys.argv,
        "artifacts": {name: _sha256_text(Path(p).read_text(encoding="utf-8")) for name, p in result.artifacts.items()},
        "verdict": result.report.verdict,
    }
    path = out / "run_manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def reload_bundle(out_dir: Path | str, catalog: LibraryCatalog | None = None) -> dict[str, object]:
    """从磁盘重载计划并重跑：验证 schema、重算校验、按输入回放并比对字节。"""
    out = Path(out_dir)
    catalog = catalog or load_catalog()
    index = json.loads((out / "plan_index.json").read_text(encoding="utf-8"))
    req = Requirement.model_validate(json.loads((out / "requirement.json").read_text(encoding="utf-8")))
    stored_report = ValidationReport.model_validate(
        json.loads((out / "validation_report.json").read_text(encoding="utf-8"))
    )

    result: dict[str, object] = {
        "loaded": True,
        "stored_verdict": stored_report.verdict,
        "input_text_restored": index.get("input_text", ""),
    }

    comp: ComponentPlan | None = None
    netlist: NetlistPlan | None = None
    if (out / "components.json").exists() and (out / "netlist_plan.json").exists():
        comp = ComponentPlan.model_validate(json.loads((out / "components.json").read_text(encoding="utf-8")))
        netlist = NetlistPlan.model_validate(json.loads((out / "netlist_plan.json").read_text(encoding="utf-8")))
        recomputed = validate_plan(req, comp, netlist, catalog)
        result["model_equal"] = recomputed.model_dump(mode="json") == stored_report.model_dump(mode="json")
        result["bytes_equal"] = _dump(recomputed) == (out / "validation_report.json").read_text(encoding="utf-8")
        result["plan_sha256"] = recomputed.plan_sha256
    else:
        result["model_equal"] = True
        result["bytes_equal"] = True

    # 可回放性：同一输入重新生成，逐字节比较确定性产物
    replayed = generate_plan(index["input_text"], catalog)
    replayed_payloads = _payloads(replayed)
    replay_equal = True
    differences: list[str] = []
    for name in ARTIFACTS:
        path = out / name
        if not path.exists():
            continue
        expected = replayed_payloads.get(name)
        if expected is None or expected != path.read_text(encoding="utf-8"):
            replay_equal = False
            differences.append(name)
    result["replay_bytes_equal"] = replay_equal
    result["replay_differences"] = differences
    result["replayed_verdict"] = replayed.report.verdict
    return result


def plan_hashes(result: PipelineResult) -> dict[str, str | None]:
    return {
        "input_sha256": result.input_sha256,
        "catalog_sha256": result.catalog_sha256,
        "plan_sha256": result.report.plan_sha256,
        "expected_netlist_sha256": result.report.expected_netlist_sha256,
    }


__all__ = [
    "ARTIFACTS",
    "PipelineResult",
    "generate_plan",
    "plan_hashes",
    "plan_sha256",
    "reload_bundle",
    "write_artifacts",
    "write_manifest",
]
