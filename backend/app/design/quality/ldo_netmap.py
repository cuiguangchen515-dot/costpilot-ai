"""Single source of truth for the AMS1117-3.3 LDO electrical contract (S2-03).

Pin numbering follows the real SOT-223 footprint used by the generator
(``SOT-223-3_TabPin2``): 1=GND, 2=VOUT (tab), 3=VIN.  Pad coordinates are
derived from the declared footprint offsets and board placement, so the
schematic net contract, PCB pad-net map, power traces and pour keep-outs
cannot drift apart.

This module never invents EDA UUIDs or copper fill.  It only describes the
electrical intent and deterministic 2-D geometry that can be checked offline;
a native readback is still required for acceptance.
"""
from __future__ import annotations

from .net_contract import ContractError, compile_contract

REFDES = ("J1", "C1", "U1", "C2", "J2")

# (pin, dx_mm, dy_mm, width_mm, height_mm, hole_mm)
FOOTPRINT_PADS = {
    "CONN-2P": (
        ("1", 0.0, -1.27, 1.8, 1.8, 1.0),
        ("2", 0.0, 1.27, 1.8, 1.8, 1.0),
    ),
    "C0805": (
        ("1", -1.27, 0.0, 1.0, 1.2, None),
        ("2", 1.27, 0.0, 1.0, 1.2, None),
    ),
    "SOT-223": (
        ("1", -4.0, -2.0, 1.0, 3.0, None),
        ("2", -2.0, 0.0, 4.0, 1.0, None),
        ("3", -4.0, 2.0, 1.0, 3.0, None),
    ),
}

FOOTPRINT_BODY = {
    "CONN-2P": (6.0, 3.8),
    "C0805": (2.0, 1.25),
    "SOT-223": (6.5, 6.0),
}

# refdes -> (footprint, x_mm, y_mm, angle)
PLACEMENTS = {
    "J1": ("CONN-2P", 6.0, 17.5, 0),
    "C1": ("C0805", 16.0, 20.0, 0),
    "U1": ("SOT-223", 26.0, 17.5, 0),
    "C2": ("C0805", 36.0, 20.0, 0),
    "J2": ("CONN-2P", 44.0, 17.5, 0),
}

# One truth table used by SCH contract, PCB PAD_NET, traces and pour keep-outs.
NET_MAP = {
    "VIN": (("J1", "1"), ("C1", "1"), ("U1", "3")),
    "VOUT": (("J2", "1"), ("U1", "2"), ("C2", "1")),
    "GND": (("J1", "2"), ("J2", "2"), ("U1", "1"), ("C1", "2"), ("C2", "2")),
}

# GND is delivered by the native copper pour, not by hand-drawn traces.
POUR_NETS = ("GND",)
# Horizontal trunk levels (mm). Chosen below the component bodies and staggered
# so VIN and VOUT stubs/trunks never cross each other.
POWER_TRUNK_MM = {"VIN": 21.5, "VOUT": 24.0}
# Through-hole input/output pins are escaped sideways to clear the adjacent GND
# pin of the same 2-pin connector instead of crossing it.
ESCAPE_X_MM = {"J1.1": 8.5, "J2.1": 41.5}


def pin_id(refdes: str, number: str) -> str:
    return f"{refdes}.{number}"


def all_pins() -> list[str]:
    return [pin_id(ref, pad[0]) for ref in REFDES for pad in FOOTPRINT_PADS[PLACEMENTS[ref][0]]]


def net_plan() -> dict:
    return {
        "nets": [{"name": net, "pins": [pin_id(r, n) for r, n in members]} for net, members in NET_MAP.items()],
        "no_connect": [],
    }


def compile_ldo_contract() -> dict:
    return compile_contract(net_plan(), all_pins())


def pad_geometry() -> dict:
    """pin id -> absolute pad centre/size in mm (angle 0 only)."""
    result = {}
    for ref in REFDES:
        footprint, x0, y0, _angle = PLACEMENTS[ref]
        for number, dx, dy, w, h, hole in FOOTPRINT_PADS[footprint]:
            result[pin_id(ref, number)] = {
                "refdes": ref, "pin": number, "x": round(x0 + dx, 4), "y": round(y0 + dy, 4),
                "w": w, "h": h, "hole": hole,
            }
    return result


def pin_net_map() -> dict:
    contract = compile_ldo_contract()
    return contract["pin_to_net"]


def pad_net_records() -> list[tuple[str, str, str]]:
    nets = pin_net_map()
    return [(p.split(".")[0], p.split(".")[1], nets[p]) for p in sorted(nets)]


def power_traces() -> list[dict]:
    """Deterministic Manhattan power routing. GND is a pour, not a trace."""
    pads = pad_geometry()
    traces = []
    for net, trunk_y in POWER_TRUNK_MM.items():
        xs = []
        for p in pins_of(net):
            pad = pads[p]
            x = ESCAPE_X_MM.get(p, pad["x"])
            xs.append(x)
            if x != pad["x"]:
                traces.append({"net": net, "start": [pad["x"], pad["y"]], "end": [x, pad["y"]]})
            if pad["y"] != trunk_y:
                traces.append({"net": net, "start": [x, pad["y"]], "end": [x, trunk_y]})
        # Split the trunk at every stub so segment endpoints coincide for
        # connectivity checks (same as the canonical-edge split in wiring).
        for a, b in zip(sorted(set(xs)), sorted(set(xs))[1:]):
            traces.append({"net": net, "start": [a, trunk_y], "end": [b, trunk_y]})
    return traces


def pins_of(net: str) -> list[str]:
    return [pin_id(r, n) for r, n in NET_MAP[net]]


def _seg_hits_rect(seg, rect, clearance):
    x1, y1 = seg["start"]
    x2, y2 = seg["end"]
    rx1, rx2, ry1, ry2 = rect
    if y1 == y2:
        overlap = min(max(x1, x2), rx2) - max(min(x1, x2), rx1)
        return overlap > 0 and (ry1 - clearance) < y1 < (ry2 + clearance)
    if x1 == x2:
        overlap = min(max(y1, y2), ry2) - max(min(y1, y2), ry1)
        return overlap > 0 and (rx1 - clearance) < x1 < (rx2 + clearance)
    raise ValueError("non-orthogonal trace segment")


def _cross(a, b):
    (ax1, ay1), (ax2, ay2) = a["start"], a["end"]
    (bx1, by1), (bx2, by2) = b["start"], b["end"]
    if ay1 == ay2 and bx1 == bx2:
        return min(ax1, ax2) <= bx1 <= max(ax1, ax2) and min(by1, by2) <= ay1 <= max(by1, by2)
    if ax1 == ax2 and by1 == by2:
        return min(bx1, bx2) <= ax1 <= max(bx1, bx2) and min(ay1, ay2) <= by1 <= max(ay1, ay2)
    return False


def validate_trace_geometry(traces=None, pads=None, clearance: float = 0.254) -> dict:
    """Offline geometric sanity: same-net connectivity, no foreign pad touch,
    no cross-net crossing.  Never a substitute for native DRC."""
    traces = power_traces() if traces is None else traces
    pads = pad_geometry() if pads is None else pads
    nets = pin_net_map()
    issues = []
    by_net = {}
    for t in traces:
        if t["net"] not in NET_MAP:
            issues.append(f"unknown net {t['net']}")
        by_net.setdefault(t["net"], []).append(t)
        if not (t["start"][0] == t["end"][0] or t["start"][1] == t["end"][1]):
            issues.append(f"{t['net']}: non-orthogonal segment")
        for p, pad in pads.items():
            if nets[p] == t["net"]:
                continue
            rect = (pad["x"] - pad["w"] / 2, pad["x"] + pad["w"] / 2,
                    pad["y"] - pad["h"] / 2, pad["y"] + pad["h"] / 2)
            if _seg_hits_rect(t, rect, clearance):
                issues.append(f"{t['net']}: trace touches foreign pad {p}")
        if t["net"] in POUR_NETS:
            issues.append(f"{t['net']}: must be a pour, not a hand-drawn trace")
    segs = list(traces)
    for i, a in enumerate(segs):
        for b in segs[i + 1:]:
            if a["net"] != b["net"] and _cross(a, b):
                issues.append(f"{a['net']}/{b['net']}: traces cross")
    for net in NET_MAP:
        if net in POUR_NETS:
            continue
        segs_net = by_net.get(net, [])
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(x, y):
            parent[find(x)] = find(y)

        for t in segs_net:
            union(tuple(t["start"]), tuple(t["end"]))
        roots = {find(tuple(pads[p][k] for k in ("x", "y"))) for p in pins_of(net)}
        if len(roots) != 1:
            issues.append(f"{net}: pins not connected by planned traces")
    return {"status": "PASS" if not issues else "FAIL", "issues": issues,
            "scope": "STATIC_TRACE_GEOMETRY_ONLY_NOT_NATIVE_DRC", "trace_count": len(traces)}


def verify_3d_bindings(records, expected: dict) -> dict:
    """records: [{refdes, supplierPart, modelUuid, source, evidence_ref}].
    PASS only with a real native-library query record; nothing is invented."""
    if not records:
        return {"status": "BLOCKED", "issues": ["no native 3D model query record"]}
    issues = []
    seen = {}
    for r in records:
        ref = r.get("refdes")
        if ref in seen:
            issues.append(f"{ref}: duplicate 3D record")
        seen[ref] = r
        uuid = str(r.get("modelUuid") or "")
        if len(uuid) not in (16, 32) or any(c not in "0123456789abcdefABCDEF" for c in uuid):
            issues.append(f"{ref}: missing/invalid real 3D model UUID")
        if r.get("source") != "native_library_query":
            issues.append(f"{ref}: 3D model not from native library query")
        if not r.get("evidence_ref"):
            issues.append(f"{ref}: 3D evidence reference missing")
    for ref, supplier in expected.items():
        if ref not in seen:
            issues.append(f"{ref}: 3D model not queried")
        elif seen[ref].get("supplierPart") != supplier:
            issues.append(f"{ref}: 3D model supplier mismatch")
    return {"status": "PASS" if not issues else "FAIL", "issues": issues}
