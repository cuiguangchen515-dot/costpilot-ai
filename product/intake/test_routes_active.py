"""Run offline from repo or portable runtime. No external board or account."""
import base64, itertools, sys, json
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from route_proof import runtime,check_project,PINS
try:root=runtime(here,sys.argv[1:])
except ValueError as exc:raise SystemExit(str(exc))
sys.path.insert(0,str(root/'brain'))
import custom_board as cb
from intake_files import InputError
if not __debug__: raise SystemExit("assertions required")

old=['rc','sensor','led','uart']
base=['supply','thermistor','sink','rx5']
bad=['sensor','led','uart']
full=old+base
def case(keys,dx=0,dy=0):
    spec=cb.modules(keys)
    assert spec==cb.modules(keys[::-1])
    spec.update(width=spec['width']+dx,height=spec['height']+dy)
    r=cb.run(dict(action='build',spec=spec))
    b=r['board']
    assert b['unconnected']==0 and b['minGap']>0 and len(b['parts'])==b['quality']['labelBoxes']
    assert not b['release'] and not b['approvedForFabrication'] and b['verifiedSavings'] is None
    assert b['width']==spec['width'] and b['height']==spec['height']
    locked={row[0]:tuple(map(float,row[4:])) for row in
            (line.split(',') for line in spec['csv'].splitlines()[1:]) if row[4]}
    for part in b['parts']:
        if part['ref'] in locked:
            assert tuple(part[k] for k in ('x','y','angle'))==locked.pop(part['ref'])
    assert not locked
    s=r['checks']['simulation']
    assert s['referencePass'] and not s['failed'] and set(s['values'])==set(s['limits'])
    assert s['status']==('PARTIAL' if 'sensor' in keys else 'PASS')
    if 'invert' in keys:
        assert sum(k.startswith('inv_') for k in s['values'])==7
    assert not s['unmodeled'] and set(s['models'])==set(keys)
    assert set(s['modeled'])|set(s['interfaceOnly'])=={part['ref'] for part in b['parts']}
    if not set(keys).intersection(cb.bench.GROUPS):
        assert 'board_rail_pp' in s['values'] and 'J3' not in s['interfaceOnly']
    if 'sensor' in keys:
        assert r['checks']['sensor']['protocol']=='PASS'
    if (dx,dy)==(0,0) and keys in (bad,full,full+['invert']):
        name='V33' if keys==bad else 'Eight' if keys==full else 'Nine'
        assert b['filename']==PINS[name]['file'],name
        info=check_project(name,base64.b64decode(r['nativeFile'],validate=True),b['sha256'])
        print('EPRO2',json.dumps(info,sort_keys=True),flush=True)
    if keys==full:
        assert len(s['values'])==34
    if keys==full+['invert']:
        assert len(s['values'])==41 and len(b['pads'])==87
    print('+'.join(keys),b['width'],b['height'],len(b['pads']),len(b['vias']),b['minGap'],
          s['status'],len(s.get('values',{})),b['sha256'],flush=True)
    return b['sha256']

# In the portable kit, independently authenticate the supplied archives.
# A regenerated archive never replaces an original.
if (here/'CostPilot').is_dir():
    for key,pin in PINS.items():
        source=here/('Mixed' if key=='Eight' else 'Cases')/pin['file']
        check_project(key,source.read_bytes(),pin['archive'],original=True)
    print('ORIGINAL EPRO2 BYTE MATCH 3/3',flush=True)
cases=[list(c) for n in range(1,5) for c in itertools.combinations(old,n)]
cases+=[['invert'],['invert','sink'],['supply','rx5','invert'],bad+['invert'],full,full+['invert']]
seen=[case(c) for c in cases]
assert case(bad)==seen[cases.index(bad)]
for d in [(2,0),(0,2),(4,4)]: case(bad,*d)
for before,after,reason in [('R20,4.7k','R20,36k','inv_current'),('R18,10k','R18,1M','inv_gate'),
                            ('G:GI S:GND D:INV','G:INV S:GND D:GI','Q11')]:
    spec=cb.modules(['invert'])
    spec['csv']=spec['csv'].replace(before,after)
    try:cb.run(dict(action='build',spec=spec))
    except InputError as e:
        assert reason in str(e),(reason,str(e))
        print('REJECT',after,e)
    else:raise AssertionError(after)
print('MATCH 24 layouts, 1 repeat, 3 fault injections | release=false')
