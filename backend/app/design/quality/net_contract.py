"""Strict pin-level contract. Input snapshots must be independently captured.
This is a comparison utility, not an EDA reader or a native DRC certificate.
"""
from __future__ import annotations
import re
from collections.abc import Mapping

PIN = re.compile(r'^[A-Za-z][A-Za-z0-9_-]*\.[A-Za-z0-9_+-]+$')

class ContractError(ValueError):
    pass

def pin_id(value):
    value = value.get('pin') if isinstance(value, Mapping) else value
    if not isinstance(value, str) or not PIN.fullmatch(value):
        raise ContractError(f'invalid pin ID: {value!r}')
    return value

def inventory(pins):
    result = set()
    for raw in pins:
        pin = pin_id(raw)
        if pin in result:
            raise ContractError(f'duplicate pin: {pin}')
        result.add(pin)
    if not result:
        raise ContractError('empty pin inventory')
    return result

def compile_contract(plan, all_pins):
    """all_pins must be the complete real symbol pin inventory, not only used pins."""
    actual = inventory(all_pins)
    mapping, groups = {}, {}
    for item in plan.get('nets', []):
        name = item.get('name')
        if not isinstance(name, str) or not name.strip() or name != name.strip() or name in groups:
            raise ContractError(f'invalid or duplicate net: {name!r}')
        members = [pin_id(p) for p in item.get('pins', [])]
        if not members:
            raise ContractError(f'empty net: {name}')
        for p in members:
            if p not in actual or p in mapping:
                raise ContractError(f'unknown or repeated pin: {p}')
            mapping[p] = name
        groups[name] = sorted(members)
    if not groups:
        raise ContractError('no nets')
    nc = set()
    for raw in plan.get('no_connect', []):
        p = pin_id(raw)
        if p not in actual or p in mapping or p in nc:
            raise ContractError(f'invalid or repeated NC: {p}')
        nc.add(p)
        mapping[p] = None
    missing = actual - mapping.keys()
    if missing:
        raise ContractError(f'unassigned real pins: {sorted(missing)}')
    return {'pin_to_net': dict(sorted(mapping.items())), 'nets': dict(sorted(groups.items())), 'no_connect': sorted(nc)}

def compare(contract, snapshot, *, schematic=False):
    """snapshot: {pins:[{pin,net}], nc_markers:[pin], evidence_ref:str}.
    No supplied snapshot/evidence is UNKNOWN, never PASS. Explicit net aliases
    must be resolved by the native adapter with separately retained evidence.
    A PCB NC pad must have net=None in the normalized snapshot, not a guessed alias.
    """
    if not isinstance(snapshot, Mapping) or not snapshot.get('evidence_ref') or not isinstance(snapshot.get('pins'), list):
        return {'status':'UNKNOWN','issues':['missing independent native snapshot/evidence']}
    errors, actual = [], {}
    for row in snapshot['pins']:
        try:
            p = pin_id(row)
            if 'net' not in row or (row['net'] is not None and (not isinstance(row['net'],str) or not row['net'].strip())):
                raise ContractError(f'missing/invalid net field: {p}')
            if p in actual:
                raise ContractError(f'duplicate observed pin: {p}')
            actual[p] = row['net']
        except (ContractError, TypeError, KeyError) as exc:
            errors.append(str(exc))
    expected = contract['pin_to_net']
    for p in sorted(expected.keys() - actual.keys()):
        errors.append(f'missing pin: {p}')
    for p in sorted(actual.keys() - expected.keys()):
        errors.append(f'unexpected pin: {p}')
    for p in sorted(expected.keys() & actual.keys()):
        if expected[p] != actual[p]:
            errors.append(f'{p}: expected {expected[p]!r}, observed {actual[p]!r}')
    if schematic:
        markers = snapshot.get('nc_markers')
        if not isinstance(markers,list):
            return {'status':'FAIL' if errors else 'UNKNOWN','issues':errors+['NC marker readback absent']}
        try:
            found = [pin_id(p) for p in markers]
            if len(found) != len(set(found)) or set(found) != set(contract['no_connect']):
                errors.append('NC markers differ from intended NC set')
        except ContractError as exc:
            errors.append(str(exc))
    return {'status':'FAIL' if errors else 'PASS','issues':errors,'evidence_ref':snapshot['evidence_ref']}

def compare_closed_loop(contract, schematic, pcb, reopened_schematic, reopened_pcb):
    reports = {name:compare(contract, snapshot, schematic=is_sch) for name,snapshot,is_sch in (
        ('schematic',schematic,True),('pcb',pcb,False),('reopened_schematic',reopened_schematic,True),('reopened_pcb',reopened_pcb,False))}
    statuses = {x['status'] for x in reports.values()}
    return {'status':'FAIL' if 'FAIL' in statuses else 'UNKNOWN' if 'UNKNOWN' in statuses else 'PASS','checks':reports,'scope':'PIN_NET_EQUIVALENCE_ONLY'}
