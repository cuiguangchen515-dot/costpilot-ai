"""Check nominal connections only. No editor APIs and no writes to projects."""
import json,sys,zipfile
from pathlib import Path
from audit7 import pins,contract
if (Path(__file__).resolve().parent.parent/'stage4/extract.py').is_file():
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'stage4'))
from extract import docs,items,props,unique
from verify import sha,check
def compare(n,project,netlist,*,pin_map=None):
    data=docs(project);pcb,=[doc for (kind,_),doc in data.items() if kind=='PCB']
    comp=unique((i,props(pcb,i)['Designator']) for i,_ in items(pcb,'COMPONENT'))
    designators=unique((r,i) for i,r in comp.items())
    actual=unique((comp[k[1]]+'.'+str(k[2]),p['padNet']) for iid,p in items(pcb,'PAD_NET') for k in [json.loads(iid)])
    def distinct(pairs):
        out={}
        for k,v in pairs:
            check(k not in out,'DUPLICATE_KEY')
            out[k]=v
        return out
    raw=json.loads(netlist.read_bytes(),object_pairs_hook=distinct)
    refs=unique((c['props']['Designator'],c['pinInfoMap']) for c in raw['components'].values())
    sch=unique((r+'.'+key,p['net']) for r,v in refs.items() for key,p in v.items())
    issues=[]
    expected=pins(n) if pin_map is None else pin_map
    required={key.split('.')[0] for key in expected}
    if set(refs)!=set(designators) or set(refs)!=required:issues.append('REFS')
    if any(k!=str(p['number']) for v in refs.values() for k,p in v.items()):issues.append('PIN_NUMBER')
    for k in sorted(set(actual)|set(expected)|set(sch)):
        if k not in expected or not expected[k]==actual.get(k)==sch.get(k):
            issues.append(dict(pin=k,expected=expected.get(k),enet=sch.get(k),pcb=actual.get(k)))
    return dict(case=n,netCheck='REVIEW' if issues else 'MATCH',diff=issues,project=sha(project),enet=sha(netlist),
        lines=len(items(pcb,'LINE')),vias=len(items(pcb,'VIA')),fills=len(items(pcb,'POURED')),nativeDRC='UNKNOWN',release=False)
if __name__=='__main__':
    try:
        n,a,b=sys.argv[1:]
        r=compare(n,Path(a),Path(b))
    except (KeyError,ValueError,TypeError,AttributeError,OSError,IndexError,zipfile.BadZipFile) as e:
        r=dict(netCheck='UNKNOWN',issue=str(e)[:160],release=False)
    print(json.dumps(r,indent=2))
    sys.exit(0 if r['netCheck']=='MATCH' else 2)
