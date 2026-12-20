"""Isolated, two-layer LDO fixture planner. M4 remains unchanged."""
import re
from math import isfinite
from uuid import uuid4
from app.requirement_ir import parse_ir
from app.design.quality.net_contract import compile_contract
from .catalog import select

REQUEST = '5V 输入，固定 1.8V 输出，负载 50mA，LDO 双层板'
TEST_BOUNDS = {'vin_min': 4.75, 'vin_max': 5.25, 'ambient_c': 25, 'layers': 2}
NUMBER = r'(?:0|[1-9][0-9]*)(?:\.[0-9]+)?'
CLAUSES = {
    'in': rf'(?:输入{NUMBER}V|{NUMBER}V输入)',
    'out': rf'(?:固定)?(?:输出{NUMBER}V|{NUMBER}V输出)',
    'load': rf'负载{NUMBER}(?:mA|A)',
    'type': r'LDO双层板',
}


def validate_text(text):
    # A narrow grammar keeps an unparsed qualifier from silently disappearing in M4.
    if not isinstance(text, str) or len(text) > 240 or re.search(r'\d\s+\d', text):
        raise ValueError('invalid request')
    clauses = re.split('[,，、]', re.sub(r'\s+', '', text))
    matched = {k for k, pattern in CLAUSES.items()
               if any(re.fullmatch(pattern, clause) for clause in clauses)}
    if len(clauses) != len(CLAUSES) or matched != set(CLAUSES):
        raise ValueError('expected one input, output, load and LDO 双层板 clause')


def plan(text, bounds):
    validate_text(text)
    if (not isinstance(bounds, dict) or set(bounds) != set(TEST_BOUNDS)
            or not all(type(x) in (int, float) and abs(x) < 1000 and isfinite(x)
                       for x in bounds.values())):
        raise ValueError('invalid fixture bounds')
    ir = parse_ir(text)
    if ir.topology.family != 'power.ldo_linear' or ir.unsupported:
        raise ValueError('unsupported topology')

    def read(path, unit):
        field = ir.design_requirements.get('power.' + path)
        if (not field or field.unit != unit or field.operator != 'EQUALS'
                or field.value_status != 'EXPLICIT' or type(field.value) not in (int, float)
                or not isfinite(field.value)):
            raise ValueError('missing or ambiguous ' + path)
        return field.value

    vin, vo, current = read('input.voltage', 'V'), read('output.voltage', 'V'), read('output.current', 'A')
    lo, hi = bounds['vin_min'], bounds['vin_max']
    if not (4.75 <= lo <= vin <= hi <= 5.25 and 0 < current <= .05
            and bounds['layers'] == 2 and bounds['ambient_c'] == 25):
        raise ValueError('outside fixture limits')
    reg, cin, cout = select(vo, lo, hi)
    groups, parts = {}, []
    for ref, device, package, signals in (
        ('U1', reg, 'SOT-223-4', ('GND', 'VOUT', 'VIN', 'VOUT')),
        ('C1', cin, '0805', ('VIN', 'GND')),
        ('C2', cout, '0805', ('GND', 'VOUT')),
    ):
        pins = {str(i): n for i, n in enumerate(signals, 1)}
        for i, net in pins.items():
            groups.setdefault(net, []).append(ref + '.' + i)
        parts.append(dict(ref=ref, supplier=device.supplier, mpn=device.mpn,
                          package=package, pins=pins))
    return dict(design_id='S2B-' + uuid4().hex, request=text, ir=ir.model_dump(mode='json'),
                assumptions=dict(bounds), scope='CANDIDATE_ONLY', parts=parts,
                operating_point=dict(input_V=vin, output_V=vo, load_A=current),
                capacitor_targets_uF=dict(input=cin.nominal_uF, output=cout.nominal_uF),
                nominal_loss_mW=round(1000 * (vin - vo) * current, 5),
                high_line_loss_mW=round(1000 * (hi - vo) * current, 5),
                nets=[dict(name=k, pins=v) for k, v in sorted(groups.items())],
                pending=[reg.pending, 'Verify symbol and pad identity, thermal and tolerance margins.',
                         'Native validation and manufacturing audit required.'])


def confirm_inventory(candidate, observed_pins):
    return compile_contract(candidate, observed_pins)
