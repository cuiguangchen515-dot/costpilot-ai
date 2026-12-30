from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/'brain'))
import intake
steps=[]
def add(action,**kw):
    q=dict(op='custom',action=action,**kw)
    r=intake.handle(json.dumps(q).encode())
    assert r['status']=='OK',r.get('reason')
    steps.append([q,r])
    return r
s=add('examples')['examples'][0].copy()
s.pop('title')
a=add('build',spec=s)
add('verify',spec=s,verify=a['archive'])
add('compare',spec=s,verify=a['archive'])
s=s|{'width':46}
add('build',spec=s)
add('stock',spec=s)
Path(sys.argv[2]).write_text(json.dumps(steps,ensure_ascii=False),encoding='utf8')
