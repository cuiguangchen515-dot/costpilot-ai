"""Verify CP60/63/66 inspection data against six decoded native projects."""
import base64
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
import active60
import core_tools as c
import layout66
import mcu63


def verify(project, doc, contract):
    d, g = project['diagram'], project['geometry']
    page, pcb = c.page(doc), c.bridge.pcb_of(doc)
    assert not project['release'] and project['nativeStatus'] == 'NOT_RUN'
    assert c.pin_map(pcb) == contract
    assert len(d['terminals']) == len(g['pads']) == len(contract) == project['counts']['pins']
    assert {id: n for id,n,*_ in g['pads']} == contract
    assert {id: n for id,n,*_ in d['terminals']} == contract
    assert set(contract.values()) == {v[3] for v in d['labels'] if v[0]=='NET'}
    assert {r['ref'] for r in project['rows']} == {v[3] for v in d['labels'] if v[0]=='Designator'}
    wires = [(str(i),pts) for i,(kind,pts) in enumerate(d['paths']) if kind=='wire']
    links = c.items(page,'LINE')
    assert len(wires) == len(links) == len(d['wireNets'])
    endpoints = set()
    for (index,points),(_,seg) in zip(wires,links):
        n = c.children(page,seg['lineGroup'])['NET']
        assert d['wireNets'][index] == n
        coords = [(seg[k+'X'],seg[k+'Y']) for k in ('start','end')]
        assert [tuple(map(float,s.split(','))) for s in points.split()] == coords
        endpoints.update((n,x,y) for x,y in coords)
    for pin,n,x,y,label in d['terminals']:
        assert (n,x,y) in endpoints and label, pin
    assert all(v[5] in contract.values() for v in g['lines'])
    assert all(v[3] in contract.values() for v in g['vias'])
    for id,n,x,y,w,h in g['pads']:
        width,height = (58,45) if project['variant'].startswith('G') else (42,29)
        assert 0 < x-w/2 < x+w/2 < width and 0 < y-h/2 < y+h/2 < height


def tests(out=None):
    projects = {}
    total = 0
    with TemporaryDirectory() as tmp:
        for module,variants in [(active60,('G2','G3')), (mcu63,('ADC','LED')), (layout66,('2L','4L'))]:
            for key in variants:
                p = module.generate(key,100)
                path = Path(tmp)/p['file']
                path.write_bytes(base64.b64decode(p['archive']))
                doc = c.docs(path)
                expected = active60.contract() if module is active60 else mcu63.contract(key if module is mcu63 else 'LED')
                verify(p,doc,expected)
                opened = module.recover(p['archive'],200)
                for field in ('archive','sha256','diagram','geometry','rows'):
                    assert p[field] == opened[field], field
                total += len(expected)
                projects[key] = p
    assert projects['G2']['geometry'] == projects['G3']['geometry']
    assert total == 220
    if out:
        out.mkdir(parents=True,exist_ok=True)
        (out/'fixture75.json').write_bytes(json.dumps(projects).encode())
    print('S73-75 MATCH | 6 designs |',total,'pin/pad pairs | 6 reopens | release=false')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Disable -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else None)
