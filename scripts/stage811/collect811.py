"""Check actual browser downloads against the four designated S8.11 fixtures."""
import hashlib,json,zipfile
from pathlib import Path

root=Path(__file__).resolve().parent
folder=root/'return811'
dest=root/'Muse_return_S811.zip'
if dest.exists():
    raise SystemExit('STOP existing '+dest.name)
def desc(name,count):
    data=(root/'fixtures'/name).read_bytes()
    return dict(name=name,sha256=hashlib.sha256(data).hexdigest(),
        format='嘉立创' if name.endswith('.epro2') else 'KiCad',
        layers=['F.Cu','In1.Cu','In2.Cu','B.Cu'],tracks=count,vias=35)
def line(a,b,width=0.2):
    return {'net':'SDA','layer':'F.Cu','width':width,'from':a,'to':b}
def expected(test):
    original=test=='spans'
    changed=test=='width'
    source,state={'spans':('A_original.zip','SAME_SPANS'),'match':('C_clean.zip','ROUTES_MATCH'),
                  'width':('D_width.kicad_pcb','ROUTE_DIFF')}[test]
    duplicate=[line([19.25,5],[20.375,5])] if original else []
    low,high=[5.625,8.375],[5.625,14.75]
    return dict(version='S8.11',scope='LINE_AND_THROUGH_VIA_ONLY',unit='mm',resolution=0.0001,
        release=False,nativeDRC='NOT_RUN',status=state,layersMatch=True,sameSpan=not changed,
        a=desc(source,114 if original else 113),b=desc('B_clean.epro2',113),
        left=[line(low,high,0.21)] if changed else duplicate,right=[line(low,high)] if changed else [],
        viaA=[],viaB=[],overlapA=duplicate,overlapB=[])
def unique(items):
    if len(dict(items))!=len(items):
        raise ValueError('DUPLICATE_KEY')
    return dict(items)
def canonical(o):
    return json.dumps(o,sort_keys=True,allow_nan=False)
issues=[]
files={}
for name in ('01_review.txt','spans.json','match.json','width.json'):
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
