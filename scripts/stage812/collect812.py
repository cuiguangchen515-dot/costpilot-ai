"""Check the four real downloads using the designated S8.12 inputs."""
import hashlib,json,zipfile
from pathlib import Path

root=Path(__file__).resolve().parent
folder=root/'return812'
dest=root/'Muse_return_S812.zip'
if dest.exists():
    raise SystemExit('STOP existing '+dest.name)
def desc(name):
    data=(root/'fixtures'/name).read_bytes()
    result=dict(name=name,sha256=hashlib.sha256(data).hexdigest())
    if not name.endswith('.enet'):
        result.update(format='KiCad' if name.endswith('.zip') else '嘉立创',
            layers=['F.Cu','In1.Cu','In2.Cu','B.Cu'],tracks=113,vias=35)
    return result

def pads(test):
    rows=[]
    if test=='prefix':
        source=json.loads((root/'fixtures/E_fields.enet').read_bytes())['components']
        for part in source.values():
            for num,p in part['pinInfoMap'].items():
                rows.append(dict(ref=part['props']['Designator'],pin=num,a='/'+p['net'],b=p['net'],reason='PREFIX'))
        rows.sort(key=lambda x:(x['ref'],x['pin']))
        if len(rows)!=49:raise ValueError('FIXTURE_COUNT')
    if test=='pad':
        rows=[dict(ref='J1',pin='1',a='GND',b='VCC',reason='NET')]
    return dict(status={'prefix':'PREFIX_ONLY','pad':'PAD_DIFF'}.get(test,'PAD_MATCH'),
                exact=49-len(rows),prefix=49 if test=='prefix' else 0,different=int(test=='pad'),
                partsA=12,partsB=12,totalA=49,totalB=49,changes=rows,codes=[])

def expected(test):
    a={'prefix':'A_kicad.zip','pad':'C_pad_test.epru'}.get(test,'D_unpacked.epru')
    decision={'prefix':'REVIEW','fields':'COMPARED_FIELDS_MATCH'}.get(test,'BLOCKED')
    schematic=dict(status='NOT_RUN')
    if test in ('fields','channel'):
        ok=test=='fields'
        schematic=desc('E_fields.enet' if ok else 'E_wrong_channel.enet')
        schematic.update(status='FIELDS_MATCH' if ok else 'BLOCKED',scope='SCHEMATIC_ENET_VS_BOARD_B',
            pads=pads(test),issues=[] if ok else [dict(ref='J1',field='channel')])
    return dict(version='S8.12',scope='ROUTES_AND_NAMED_PADS',unit='mm',resolution=0.0001,
        release=False,nativeDRC='NOT_RUN',status='ROUTES_MATCH',layersMatch=True,sameSpan=True,
        a=desc(a),b=desc('B_native.epro2'),left=[],right=[],viaA=[],viaB=[],overlapA=[],overlapB=[],
        decision=decision,pads=pads(test),schematic=schematic)
def unique(items):
    if len(dict(items))!=len(items):
        raise ValueError('DUPLICATE_KEY')
    return dict(items)
def canonical(o):
    return json.dumps(o,sort_keys=True,allow_nan=False)
issues=[]
files={}
for name in ('01_review.txt','prefix.json','pad.json','fields.json','channel.json'):
    p=folder/name
    if not p.is_file() or p.is_symlink() or p.stat().st_size>200000:
        issues.append(name+' MISSING_OR_UNSUPPORTED')
        continue
    data=files[name]=p.read_bytes()
    try:
        text=data.decode('utf-8-sig')
        if name.endswith('.json'):
            if canonical(json.loads(text,object_pairs_hook=unique))!=canonical(expected(p.stem)):
                issues.append(name+' DIFF')
        elif not text.strip():
            issues.append(name+' EMPTY')
    except (ValueError,RecursionError):
        issues.append(name+' INVALID')
check=dict(decision='BLOCKED' if issues else 'FILES_MATCH_PENDING_REVIEW',issues=issues,
    nativeDRC='NOT_RUN',release=False,sha256={n:hashlib.sha256(b).hexdigest() for n,b in files.items()})
with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
    for name,data in files.items():
        z.writestr(name,data)
    z.writestr('check.json',json.dumps(check,ensure_ascii=False,indent=2))
with zipfile.ZipFile(dest) as z:
    if z.testzip() is not None: raise SystemExit('ZIP_ERROR')
print(check['decision'],issues,dest.name,hashlib.sha256(dest.read_bytes()).hexdigest())
raise SystemExit(2 if issues else 0)
