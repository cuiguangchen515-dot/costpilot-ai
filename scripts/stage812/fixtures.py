"""Offline test projections only. No source project metadata in the .enet fixture."""
import sys,json,shutil,zipfile,re
from pathlib import Path
clean,sch,out=map(Path,sys.argv[1:])
out.mkdir(parents=True,exist_ok=True)
for ext,target in [('zip','A_kicad.zip'),('epro2','B_native.epro2')]:
    item,=clean.glob('*.'+ext)
    shutil.copyfile(item,out/target)
with zipfile.ZipFile(out/'B_native.epro2') as z:
    board,=(n for n in z.namelist() if n.endswith('.epru'))
    raw=z.read(board)
rows=raw.splitlines(keepends=True)
pcb=False
for i,row in enumerate(rows):
    if not row.strip():continue
    h,b=row.split(b'||',1)
    head=json.loads(h)
    if head['type']=='DOCHEAD':pcb=json.loads(b.strip().rstrip(b'|'))['docType']=='PCB'
    if pcb and head['type']=='PAD_NET' and json.loads(head['id'])[1:3]==['ie0','1']:
        hit=i
        break
else:raise ValueError('J1.1 NOT FOUND')
if b'"padNet":"VCC"' not in rows[hit]:raise ValueError('J1.1 NET')
rows[hit]=rows[hit].replace(b'"padNet":"VCC"',b'"padNet":"GND"')
bad=b''.join(rows)
if bad.count(b'"padNet":"GND"')!=raw.count(b'"padNet":"GND"')+1:raise ValueError('MUTATION')
(out/'C_pad_test.epru').write_bytes(bad)
(out/'D_unpacked.epru').write_bytes(raw)
keys=['Designator','Channel ID','Unique ID','Footprint','Device','Symbol']
def project(row):
    return dict(props={k:row['props'][k] for k in keys},
        pinInfoMap={n:dict(net=p['net'],number=p['number']) for n,p in row['pinInfoMap'].items()})
parts={k:project(v) for k,v in json.loads(sch.read_bytes())['components'].items()}
if len(parts)!=12:raise ValueError('COUNT')
for variant in ['fields','wrong_channel']:
    if variant=='wrong_channel':
        one,=(v for v in parts.values() if v['props']['Designator']=='J1')
        one['props']['Channel ID']='TEST_ONLY_CHANNEL'
    (out/('E_'+variant+'.enet')).write_bytes(json.dumps(dict(testOnly=True,components=parts),indent=2).encode())
