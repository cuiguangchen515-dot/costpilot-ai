"""确定性序列化、持久化与回放（M4.2）。"""
from __future__ import annotations

import json

from .schema import CandidateSet, TopologyIR


def dump_topology_ir(ir: TopologyIR) -> str:
    return ir.canonical()


def load_topology_ir(text: str) -> TopologyIR:
    return TopologyIR.model_validate(json.loads(text))


def dump_candidate_set(candidate_set: CandidateSet) -> str:
    return candidate_set.canonical()


def load_candidate_set(text: str) -> CandidateSet:
    return CandidateSet.model_validate(json.loads(text))


def replay_candidate_set(candidate_set: CandidateSet) -> CandidateSet:
    """序列化 → 反序列化，返回回放结果；调用方比较 sha256 是否一致。"""
    return load_candidate_set(dump_candidate_set(candidate_set))


def replay_topology_ir(ir: TopologyIR) -> TopologyIR:
    return load_topology_ir(dump_topology_ir(ir))


__all__ = [
    "dump_candidate_set",
    "dump_topology_ir",
    "load_candidate_set",
    "load_topology_ir",
    "replay_candidate_set",
    "replay_topology_ir",
]
