"""persistence_validator：保存 / 关闭 / 重开前后的对象与哈希一致性。

约束：
  - 只读比较，不自动修复；
  - 文件哈希变化如实记录，以对象与网表成员一致性为主判据；
  - 关闭使用 ``session close --destroy``，重开使用 ``open --path``。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .cli import sha256_file
from .component_placer import snapshot_components
from .project_manager import ProjectRef, close, open_project

KEY_PROPS = ["Value", "Supplier Part", "Manufacturer Part", "Symbol", "Footprint", "Device", "Unique ID"]


def snapshot(
    cli: Any,
    project: ProjectRef,
    designators: list[str],
    primitive_ids: dict[str, str] | None = None,
    *,
    workdir: Path,
    log_prefix: str = "persist",
) -> dict[str, Any]:
    return snapshot_components(
        cli, project, designators, primitive_ids, workdir=workdir, log_prefix=log_prefix
    )


def hash_files(eprj3: Path, esch2: Path | None = None) -> dict[str, str]:
    paths = {"eprj3": Path(eprj3)}
    if esch2 is not None:
        paths["esch2"] = Path(esch2)
    return {name: sha256_file(path) for name, path in paths.items() if path.exists()}


def reopen(
    cli: Any,
    project: ProjectRef,
    *,
    workdir: Path,
    log_prefix: str = "persist",
) -> ProjectRef:
    """关闭并重开同一工程，返回新会话引用。"""
    close(cli, project, log_prefix=f"{log_prefix}_close")
    reopened = open_project(
        cli,
        project.eprj3,
        schematic_name=project.schematic_name,
        workdir=workdir,
        log_prefix=f"{log_prefix}_reopen",
    )
    return reopened


def canon_segments(line: list[Any]) -> list[str]:
    pts = [(line[i], line[i + 1]) for i in range(0, len(line) - 1, 2)]
    segs = []
    for a, b in zip(pts, pts[1:]):
        if a == b:
            continue
        segs.append("|".join(sorted([f"{a[0]},{a[1]}", f"{b[0]},{b[1]}"])))
    return sorted(segs)


def comp_snapshot(comp: dict[str, Any]) -> dict[str, Any]:
    detail = comp.get("detail") or {}
    props = detail.get("properties") or {}
    return {
        "primitiveId": detail.get("primitiveId"),
        "designator": detail.get("designator"),
        "position": {
            "x": detail.get("x"), "y": detail.get("y"),
            "rotation": detail.get("rotation"), "mirror": detail.get("mirror"),
        },
        "properties": {k: props.get(k) for k in KEY_PROPS},
        "pins": [(p.get("pinNumber"), p.get("pinName"), p.get("x"), p.get("y")) for p in comp.get("pins") or []],
    }


def wire_snapshot(wire: dict[str, Any]) -> dict[str, Any]:
    return {"id": wire.get("id"), "net": wire.get("net"), "segments": canon_segments(wire.get("line") or [])}


def _diff_dict(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    keys = sorted(set(a) | set(b))
    return {k: {"before": a.get(k), "after": b.get(k)} for k in keys if a.get(k) != b.get(k)}


def diff(
    before: dict[str, Any],
    after: dict[str, Any],
    hashes_before: dict[str, str],
    hashes_after: dict[str, str],
    line_counts: tuple[int, int] | None = None,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schema": "ReopenDiff.v1",
        "structure": {
            "before": before.get("structure"),
            "after": after.get("structure"),
            "identical": before.get("structure") == after.get("structure"),
        },
        "components": [],
        "wires": {},
        "hashBefore": hashes_before,
        "hashAfter": hashes_after,
        "fileChanged": {name: hashes_before.get(name) != hashes_after.get(name) for name in set(hashes_before) | set(hashes_after)},
    }

    c0 = {c["refdes"]: comp_snapshot(c) for c in before.get("components") or []}
    c1 = {c["refdes"]: comp_snapshot(c) for c in after.get("components") or []}
    comp_ok = True
    for refdes in sorted(set(c0) | set(c1)):
        d = _diff_dict(c0.get(refdes, {}), c1.get(refdes, {}))
        if d:
            comp_ok = False
        report["components"].append({"refdes": refdes, "identical": not d, "diff": d})
    report["componentsIdentical"] = comp_ok and set(c0) == set(c1)

    w0 = [wire_snapshot(w) for w in before.get("wires") or []]
    w1 = [wire_snapshot(w) for w in after.get("wires") or []]
    by_id0 = {w["id"]: w for w in w0}
    by_id1 = {w["id"]: w for w in w1}
    wire_diffs = [
        {"id": wid, "before": by_id0.get(wid), "after": by_id1.get(wid)}
        for wid in sorted(set(by_id0) | set(by_id1))
        if by_id0.get(wid) != by_id1.get(wid)
    ]
    nets0 = sorted((w["id"], w["net"]) for w in w0)
    nets1 = sorted((w["id"], w["net"]) for w in w1)
    report["wires"] = {
        "countBefore": len(w0),
        "countAfter": len(w1),
        "netCountBefore": len({w["net"] for w in w0}),
        "netCountAfter": len({w["net"] for w in w1}),
        "idsBefore": sorted(by_id0),
        "idsAfter": sorted(by_id1),
        "netsBefore": nets0,
        "netsAfter": nets1,
        "diffs": wire_diffs,
        "identical": (not wire_diffs) and len(w0) == len(w1),
    }
    report["lineCount"] = list(line_counts) if line_counts else None
    report["identical"] = bool(
        report["structure"]["identical"] and report["componentsIdentical"] and report["wires"]["identical"]
    )
    report["note"] = "fileChanged=true 仅表示 EDA 关闭时可能自动写盘；以对象与网表一致性为主判据，但如实披露。"
    return report


def validate(
    cli: Any,
    project: ProjectRef,
    designators: list[str],
    primitive_ids: dict[str, str] | None,
    *,
    workdir: Path,
    esch2_path: Path | None = None,
    log_prefix: str = "persist",
) -> dict[str, Any]:
    """关闭前快照 → 哈希 → 关闭重开 → 复读快照 → 差异。"""
    before = snapshot(
        cli, project, designators, primitive_ids, workdir=workdir, log_prefix=f"{log_prefix}_before"
    )
    hashes_before = hash_files(project.eprj3, esch2_path)
    reopened = reopen(cli, project, workdir=workdir, log_prefix=log_prefix)
    after = snapshot(
        cli, reopened, designators, primitive_ids, workdir=workdir, log_prefix=f"{log_prefix}_after"
    )
    hashes_after = hash_files(reopened.eprj3, esch2_path)
    report = diff(before, after, hashes_before, hashes_after)
    return {
        "schema": "PersistenceValidation.v1",
        "before": before,
        "after": after,
        "diff": report,
        "project": reopened,
        "hashesBefore": hashes_before,
        "hashesAfter": hashes_after,
        "ok": bool(report["identical"]),
    }


__all__ = [
    "KEY_PROPS",
    "canon_segments",
    "comp_snapshot",
    "diff",
    "hash_files",
    "reopen",
    "snapshot",
    "validate",
    "wire_snapshot",
]
