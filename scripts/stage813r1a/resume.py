"""Read-only checks for one stopped R1 project. No editor automation or import files."""
import sys
import json
import zipfile
import hashlib
import shutil
import subprocess
from pathlib import Path
from diagnosis import g,geometry_signature,fills
ALLOWED=g.ALLOWED|{'repoured.epro2','repour.pdf','repour.png','clearance.txt'}
READY='REPOUR_ONLY'
PERMIT='ONLY_CHANNEL_MISMATCH_REPORTED'
STEPS=['resume','repour','gate','preview','applied','check']

def clearance(path):
    g.require(path)
    lines=path.read_text(encoding='utf-8-sig').strip().splitlines()
    fields=g.unique(x.split('=',1) for x in lines if '=' in x)
    g.check(len(lines)==len(fields)==7 and set(fields)=={'checks','errors','spacing','other','netMismatch','warnings','unrouted'},
            'FILL_CLEARANCE_FORM')
    g.check(all(x.isascii() and x.isdecimal() and len(x)<=5 for x in fields.values()),'FILL_NUMBERS')
    fields={k:int(v) for k,v in fields.items()}
    g.check(fields==dict(checks=126,errors=1,spacing=0,other=0,netMismatch=1,warnings=0,unrouted=0),
            'POST_REPOUR_DRC_NOT_CLEAR')
    return fields

def check_state(base,f,expected):
    p=f/'before.epro2'
    sch=f/'schematic.enet'
    pcb=f/'pcb.enet'
    g.require(p)
    g.check(g.title(p)==g.NAME,'PROJECT_TITLE')
    result=g.baseline(base,p,sch,pcb)
    g.check(result['projectHash']==expected['projectHash'],'NOT_ORIGINAL_PROJECT')
    g.check(result['directMatches']==0 and result['sourceChannels']==expected['channels'],'BINDINGS_CHANGED')
    g.check(geometry_signature(p)==expected['recordDigest'],'PRE_EXISTING_EDIT')
    g.check(fills(p)==expected['before'],'ORIGINAL_FILL_STATE_CHANGED')
    return result

def repour(base,f,expected):
    p=f/'repoured.epro2'
    d=g.native(p)
    g.check(g.title(p)==g.NAME,'WRONG_PROJECT_TITLE')
    g.check(geometry_signature(p)==expected['recordDigest'],'DESIGN_OR_RULE_CHANGED')
    g.check(all(v['channel'] in ('',None) for v in g.facts(d).values()),'EARLY_SYNC')
    new=fills(p)
    g.check(new==expected['historicalRebuilt'],'REPOUR_DIFF_OR_STALE')
    return dict(sha256=g.sha(p),matchingHistoricalFills=2,channels=0,designPreserved=True)

def review(base,f,action):
    r=dict(decision='BLOCKED',release=False,nativeDRC='PENDING_OPERATOR_REVIEW',issues=[],phase=action)
    try:
        expect=g.read(base/'evidence.json')
        g.check(f.is_dir() and not f.is_symlink(),'NEED_INIT')
        for file in f.iterdir():
            g.check(file.name in ALLOWED,'UNEXPECTED '+file.name)
            g.require(file)
        r['files']={p.name:g.sha(p) for p in sorted(f.iterdir())}
        r['observed']=g.diagnostic(f)
        r['original']=check_state(base,f,expect)
        if action=='resume':
            r['decision']=READY
            return r
        r['repour']=repour(base,f,expect)
        if action=='repour':
            r['decision']='TWO_FILLS_MATCH_RUN_DRC'
            return r
        r['operatorBaseline']=clearance(f/'clearance.txt')
        if action=='gate':
            r['decision']=PERMIT
            return r
        r['preview']=g.preview(f/'changes.csv',r['original']['sourceChannels'])
        if action=='preview':
            r['decision']=g.READY
            return r
        src=f/'repoured.epro2'
        sch=f/'schematic.enet'
        r['sync']=g.post(base,src,f/'synced.epro2',sch,None)
        if action=='applied':
            r['decision']='SYNC_MATCH_5_OF_5'
            return r
        r['reopen']=g.post(base,src,f/'after.epro2',sch,True)
        g.check(fills(f/'after.epro2')==expect['historicalRebuilt'],'REOPEN_FILL_CHANGED')
        r['bom']=g.final_exports(base,f)
        g.require(f/'01_review.txt')
        g.check((f/'01_review.txt').read_bytes().strip()!=(base/'01_review.txt').read_bytes().strip(),'EMPTY_REVIEW')
        r['decision']=g.PENDING
    except Exception as exc:
        r['issues'].append(type(exc).__name__+' '+str(exc)[:200])
    return r

def main(base,action):
    g.check(action in [*STEPS,'init','pack'],'UNKNOWN_ACTION')
    subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
    f=base/'return813R1a'
    if action=='init':
        f.mkdir()
        for name in ('01_review.txt','clearance.txt'):
            shutil.copyfile(base/name,f/name)
        print('READY EXISTING R1 ONLY',g.NAME)
        return 0
    g.check(f.is_dir() and not f.is_symlink(),'NEED_INIT')
    r=review(base,f,'check' if action=='pack' else action)
    print(json.dumps({k:v for k,v in r.items() if k not in ('files','observed')},ensure_ascii=False,indent=2))
    if action=='pack':
        dest=base/'Muse_return_S813R1a.zip'
        g.check(not dest.exists(),'OUTPUT_EXISTS')
        payload={}
        for p in sorted(f.iterdir()):
            g.check(p.name in ALLOWED,'UNEXPECTED '+p.name)
            g.require(p)
            payload[p.name]=p.read_bytes()
        def digests():return {k:hashlib.sha256(v).hexdigest() for k,v in payload.items()}
        g.check(digests()==r.get('files'),'EVIDENCE_CHANGED')
        payload['check.json']=json.dumps(r,indent=2,ensure_ascii=False).encode()
        payload['SHA256SUMS.txt']=''.join(v+'  '+k+'\n' for k,v in digests().items()).encode()
        with zipfile.ZipFile(dest,'x',8) as z:
            for n,v in payload.items():z.writestr(n,v)
        with zipfile.ZipFile(dest) as z:g.check(z.testzip() is None,'CRC')
        print(dest.name,dest.stat().st_size,g.sha(dest))
    return 2 if r['issues'] else 0
