"""Deterministic comparisons for independent schematic sheets, never PCB or pricing data."""
from itertools import combinations
from math import hypot

from .planner import audit, require
from .sheet import inspect_frame


def metrics(page):
    audit(page)
    clearance = inspect_frame(page)
    length = turns = 0
    for line in page['lines']:
        last_vertical = None
        for (x, y), (a, b) in zip(line['path'], line['path'][1:]):
            length += abs(a-x) + abs(b-y)
            vertical = x == a
            turns += int(last_vertical is not None and vertical != last_vertical)
            last_vertical = vertical

    def separation(a, b):
        return hypot(max(0, a[0]-b[2], b[0]-a[2]), max(0, a[1]-b[3], b[1]-a[3]))

    gap = min(separation(a, b) for a, b in combinations(page['bodies'].values(), 2))
    return dict(wireLength=length, pathTurns=turns, minPartGap=round(gap, 2),
                titleClearance=clearance)


def compare(compact, wide):
    def inventory(p):
        return sorted((v['ref'], v['supplier'], v['mpn'], v['value']) for v in p['parts'])
    require(compact['profile']==wide['profile'] and compact['nets']==wide['nets']
            and inventory(compact)==inventory(wide), 'unequal comparison inputs')
    rows = [metrics(compact), metrics(wide)]
    shortest = min(r['wireLength'] for r in rows)
    for row in rows:
        row['lengthScore'] = round(100*shortest/row['wireLength'], 1)
    return dict(compact=rows[0], wide=rows[1])


def parts_list(pages):
    items = {}
    for i, page in enumerate(pages, 1):
        seen = set()
        for item in page['parts']:
            ref = item['ref']
            require(ref and ref not in seen, 'duplicate reference on page')
            seen.add(ref)
            code = item['supplier']
            require(bool(code and item['mpn']), 'missing ordering identity')
            row = items.setdefault(code, dict(supplier=code, mpn=item['mpn'],
                                   value=item['value'], refs=[], quantity=0))
            require((row['mpn'],row['value'])==(item['mpn'],item['value']),
                    'conflicting part identity '+code)
            row['refs'].append(f'P{i}.{ref}')
            row['quantity'] += 1
    return list(items.values())
