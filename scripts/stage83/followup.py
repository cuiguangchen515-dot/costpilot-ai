"""Offline S8.2 evidence supplement. Do not infer a missing channel or symbol."""
import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage82'))
from bridge import check,sha,origin,net_profile,inspect,candidate,parts,pair,check_symbols

def fingerprint(net):
    pid=json.loads(net.read_bytes()).get('projectId')
    check(isinstance(pid,str) and pid.strip(),'NO_PROJECT_ID')
    return hashlib.sha256(pid.encode()).hexdigest()

def run(base,tier,f,*,candidate_path=None):
    check(tier in ('standard','direct','guard','final'),'BAD_STAGE')
    last=tier=='final'
    t='guard' if last else tier
    net=f/'schematic.enet'
    r=dict(tier=t,step=tier,release=False,nativeDRC='UNKNOWN',decision='BLOCKED')
    try:
        r['enetSHA']=sha(net);r['source']=net_profile(net)
        check(r['source']['profile']=='SCH_FIELDS_PRESENT','SCHEMATIC_ENET_REQUIRED')
        identity=fingerprint(net)
        registry=json.loads((base/'snap/index.json').read_bytes())
        if not last:
            entry=registry[t]
            pro=base/'snap'/(t+'.snapshot')
            check(sha(pro)==entry['snapshotSHA'],'STALE_INPUT')
            check(origin(pro,'LDO',t,t=='guard')==entry['title'],'TITLE')
            check(identity==entry['projectHash'],'PROJECT_ID_DIFF')
            r['original']=entry['originalSHA']
        else:
            pro=f/'after.epro2'
            r['pair']=pair(f,'LDO','guard',False)
            check(identity not in {a['projectHash'] for a in registry.values()},'OLD_PROJECT_ID')
            previous=candidate_path or f.parent/'guard'/'CP82_LDO_guard_REVIEW.epro2'
            check(previous.is_file(),'MISSING_CANDIDATE')
            check(check_symbols(previous,net)==check_symbols(pro,net),'CANDIDATE_BINDING_DRIFT')
            r['candidateInput']=sha(previous)
        ref=base/'ref'/t/'LDO'
        gate=inspect(ref,'LDO',t,pro,net);r['comparison']=gate
        if tier=='guard':
            check(set(gate['issues'])=={'FIELD_DIFF','ATTRIBUTE_DIFF'},'UNEXPECTED_GUARD_RESULT')
            r['candidate']=candidate(ref,'LDO',t,pro,net,f,gate)
            return r,3
        if not gate['issues'] and gate['fileCheck']=='MATCH':
            r['decision']='PENDING_WEB_EVIDENCE'
            return r,0
    except Exception as exc:
        r['error']=type(exc).__name__+' '+str(exc)[:180]
    return r,2

if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser()
    a.add_argument('step',choices=['standard','direct','guard','final'])
    a.add_argument('output',type=Path,help='Root of this new evidence folder')
    args=a.parse_args()
    root=Path(__file__).resolve().parents[2]
    report,status=run(root,args.step,args.output/args.step)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    sys.exit(status)
