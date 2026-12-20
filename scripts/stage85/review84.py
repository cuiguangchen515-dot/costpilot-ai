"""Recompute prior results without writing to evidence. Usage: review84.py kit84 return84 NEW_DIR"""
from gate import *
from bridge import inspect
import tempfile,shutil
def review(old,ret,out):
    out.mkdir(exist_ok=False)
    def save(name,v):(out/(name+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf8')
    overview={}
    with tempfile.TemporaryDirectory() as td:
        for tier,status in [('standard',0),('direct',0),('guard',3)]:
            f=ret/'A83'/tier
            tmp=Path(td)/tier;tmp.mkdir()
            shutil.copyfile(f/'schematic.enet',tmp/'schematic.enet')
            report,code=run(old/'S83',tier,tmp)
            check(code==status and report==read(f/'check.json'),'REPLAY_'+tier)
            if tier=='guard':
                check(sha(tmp/GUARD)==sha(f/GUARD)==DIGEST,'GUARD_BYTES')
                gate=inspect(old/'S83/ref/guard/LDO','LDO','guard',tmp/GUARD,tmp/'schematic.enet')
                check(set(gate['issues'])=={'GND_POURS','NO_FRESH_FILL_RECORDS'} and gate['netCheck']=='MATCH','PRE_REPOUR')
                save('pre-repour',gate)
            overview[tier]=dict(exitCode=code,issues=report['comparison']['issues'],result=report['decision'])
            save(tier,report)
    for case in ['LDO2','NODE4','NODE6']:
        f=ret/case
        r=evaluate(old,case,f,legacy=True);s=r['importGate'];diff=s['evidence']['diff']
        n=5 if case=='LDO2' else 42
        check(r['decision']=='BLOCKED' and len(r['issues'])==n+(1 if n==5 else 2) and
              r['bom']['components']==n and r['nativeChannelMatches']==0 and r['datasheetCount']==n,'COVERAGE')
        check(len(s['attributeDelta'])==2*n and not r['globalSymbols'],'UNEXPECTED_ATTRIBUTE')
        check(len(diff)==(0 if n==5 else 142) and all(q['expected']==q['pcb']=='/'+q['enet'] for q in diff),'PIN_DIFF')
        check(s['issues']==(['ATTRIBUTE_DIFF'] if n==5 else ['PIN_OR_NET_NAME','ATTRIBUTE_DIFF']),'OTHER_DIFF')
        save(case,r)
        overview[case]=dict(components=n,rails=s['railCount'],exactNetDiff=len(diff),blankDatasheet=n,
            missingNativeChannel=n,segments=s['evidence']['lines'],vias=s['evidence']['vias'],fills=s['evidence']['fills'],
            result=r['decision'],nativeDRC='1 each round per operator; screenshots missing',release=False)
    save('summary',overview);print(json.dumps(overview,indent=2))
if __name__=='__main__':review(*map(Path,sys.argv[1:]))
