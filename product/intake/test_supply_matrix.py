"""Electrical-only replay. Matches the layout suite inputs, skips copper generation."""
from pathlib import Path
import itertools, sys, json, collections, os
from unittest.mock import patch
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/'brain'))
import custom_board as cb, aht20_model as sensor
from intake_files import InputError
if not __debug__:raise SystemExit('Assertions required')
old=['rc','sensor','led','uart']
mixed=['sensor','led','uart']
eight=old+['supply','thermistor','sink','rx5']
cases=[(list(c),0,0) for n in range(1,5) for c in itertools.combinations(old,n)]
cases.extend((c,0,0) for c in (['invert'],['invert','sink'],['supply','rx5','invert'],
                               mixed+['invert'],eight,eight+['invert']))
cases.extend((mixed,x,y) for x,y in ((2,0),(0,2),(4,4)))

def run(spec):
    size,parts,_=cb.parse(spec)
    placed,pads=cb.place(parts,size)
    sim=cb.bench.simulate(dict(parts=placed,digest=cb.digest(spec)),cb.modules)
    return sim,len(pads),{a['ref'] for a in placed}

rows=[]
for keys,x,y in cases:
    v=cb.modules(keys)
    v.update(width=v['width']+x,height=v['height']+y)
    s,np,refs=run(v)
    assert s['status']==('PARTIAL' if 'sensor' in keys else 'PASS'),(keys,s.get('failed'),s['status'])
    assert s['referencePass'] and s['electricalPass']==('sensor' not in keys)
    assert not s['unmodeled'] and set(s['values'])==set(s['limits']) and s['exitCode']==0
    assert set(s['models'])==set(keys) and set(s['modeled'])|set(s['interfaceOnly'])==refs
    assert set(s['modeled']).isdisjoint(s['interfaceOnly'])
    if set(keys)<=set(old):
        assert 'J3' not in s['interfaceOnly'] and 'board_draw_a' in s['values']
    if 'sensor' in keys:
        assert not sensor.accuracy_sweep()['siliconVerified'] and 'U1' in s['interfaceOnly']
    rows.append(dict(modules=keys,width=v['width'],height=v['height'],pads=np,simulation=s))
counts=collections.Counter(r['simulation']['status'] for r in rows)
assert counts=={'PASS':10,'PARTIAL':14} and len({r['simulation']['board'] for r in rows})==24
faults=[]
for key,oldval,newval,why in [('rc','R1,1k','R1,36k','filt_pp'),('led','R6,1k','R6,10k','led_on_a'),
        ('uart','R7,100R','R7,1k','tx_load'),('sensor','C3,10u','C3,1u','bias3_pp_a'),
        ('led','G:GATE S:GND D:KLED','G:KLED S:GND D:GATE','Q1'),('rc','J1,HOST','J1,EDIT','J1')]:
    v=cb.modules([key])
    v['csv']=v['csv'].replace(oldval,newval)
    try:s=run(v)[0]
    except InputError as exc:assert why in str(exc),exc
    else:assert s['status']=='BLOCKED' and why in s['failed'],s['status']
    faults.append(why)
with patch.dict(os.environ,NGSPICE_BIN='missing-engine'):
    assert run(cb.modules(['rc']))[0]['status']=='NOT_INSTALLED'
for item in cb.EXAMPLES:
    assert run({k:v for k,v in item.items() if k!='title'})[0]['status']=='NO_MODEL'
report=dict(scope='NETLIST_AND_PLACEMENT_ONLY',release=False,rows=rows,summary=counts,
            accuracy=sensor.accuracy_sweep(),rejected=faults,verifiedSavings=None)
if len(sys.argv)>2:
    with Path(sys.argv[2]).open('x',encoding='utf8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
print('MATCH',counts,'measurements',sum(len(r['simulation']['values']) for r in rows),'faults',faults)
