"""Verify the original return without running any submitted code."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage85'))
from batch85 import batch
from gate import check,parts,docs,items,attrs,pcb_of,read,sha

def review(kit,ret):
    result=batch(kit,ret)
    check(json.loads(json.dumps(result))==read(ret/'check.json'),'REPLAY_DIFF')
    groups=result['groups']
    g=groups['final']
    comp=g['candidateGate']['comparison']
    check(not g['issues'] and g['nativeChannelMatches']==g['bom']['components']==6 and
          comp['pinCount']==14 and comp['netCheck']=='MATCH' and comp['fills']==2,'GUARD')
    out=dict(guard=dict(web='operator 0/0, closed both tabs and reopened, images missing',
        files=g['decision'],pins=14,channels=6,legacySymbols=g['globalSymbols']),
        NODE4='operator g_bidirectional auto-repair, no source files',NODE6='NOT_RUN',release=False)
    for name in ('LDO_A','LDO_B'):
        f=ret/name;v=groups[name]
        check(v['importGate']['evidence']['netCheck']=='MATCH' and v['nativeChannelMatches']==0 and
              v['datasheetCount']==0 and v['bom']['components']==5 and v['decision']=='BLOCKED','DIAG')
        rows={}
        for stage in ('before','after'):
            d=docs(f/(stage+'.epro2'));pcb=attrs(pcb_of(d))
            for ref,a in parts(f/'schematic.enet').items():
                dev,=items(d['DEVICE',a['Device']],'META')
                c,t=pcb[ref]
                row=dict(footprint=a['Footprint'],device=a['Device'],source=a['Channel ID'],
                         native=c['attrs'].get('Channel ID'),custom=t.get('Channel ID'),
                         deviceProperty=dev[1]['attributes'].get('Channel ID'))
                check(row==rows.setdefault(ref,row),'DRIFT')
        out[name]=rows
    a,b=out['LDO_A'],out['LDO_B']
    check(len(set(q['source'] for q in a.values()))==5,'A_SOURCE')
    for ref,q in b.items():
        check(q['native'] is None and q['custom']==a[ref]['source'] and q['deviceProperty']==q['source'],'BAD_COMPARISON')
    for r,s in [('J1','J2'),('C1','C2')]:
        check(b[r]['source']==b[s]['source'] and b[r]['footprint']==b[s]['footprint'] and
              b[r]['device']!=b[s]['device'],'COLLISION')
    out['checkSHA']=sha(ret/'check.json')
    return out
if __name__=='__main__': print(json.dumps(review(*map(Path,sys.argv[1:])),indent=2))
