"""S8.13-R1b. Existing post-sync snapshot only. Never launches an editor."""
import sys
import json
import zipfile
import hashlib
import shutil
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'stage813r1a'))
from diagnosis import g, digest, fills, geometry_signature

STEPS = ['resume','first','check']
ALLOWED = {'current.epro2','schematic.enet','after.epro2','reopen.enet','bom.xlsx',
           '01_review.txt','notes.txt','rounds.txt'}
ALLOWED.update(f'{name}.{ext}' for name in ('drc1','drc2','scope1','scope2','silk','stop')
               for ext in ('pdf','png'))


def snapshot(base, project, net):
    lock = g.read(base/'lock.json')
    d = g.native(project)
    g.require(net)
    g.check(g.title(project)==g.NAME, 'PROJECT_TITLE')
    g.check(g.net_profile(net)['profile']=='SCH_FIELDS_PRESENT','USE_SCHEMATIC_SCOPE')
    g.check(g.fingerprint(net)==lock['projectHash'], 'WRONG_PROJECT')
    b = g.parts(net)
    g.check(digest(b)==lock['partsHash'], 'SCHEMATIC_BINDINGS_CHANGED')
    raw = g.read(net)['components']
    g.check(len(raw)==5 and all(i and v['props'][g.KEY]==i for i,v in raw.items()),'ENET_UID')
    proof = base/'proof/LDO2'
    plan = g.read(proof/'routes.json')
    want = g.expected(plan['board'])
    g.check(g.board_map(d)==want, 'PAD_OR_NET_CHANGED')
    links = g.facts(d)
    for ref,x in links.items():
        g.check(all(x[k] for k in ('uidMatch','deviceMatch','symbolLinked','footprintLinked'))
                and not x['custom'], 'BINDING '+ref)
        g.check(x['channel']==lock['channels'][ref]==b[ref][g.CHANNEL], 'CHANNEL '+ref)
    g.check(not g.delta(g.pcb_of(d),b), 'SYNC_DELTA')
    geo = g.geometry(d,plan,b,filled=True)
    g.check(fills(project)==lock['fills'], 'GND_FILL_CHANGED')
    g.check(geometry_signature(project)==lock['records'], 'POST_SYNC_RECORD_DRIFT')
    g.check(g.compare('LDO2',project,net,pin_map=want)['netCheck']=='MATCH', 'NET_DIFF')
    rails = g.rail_map(proof,want)
    g.check(len(rails)==12 and len(g.check_symbols(project,net,rails=rails))==5, 'SYMBOL_OR_RAIL')
    return dict(projectSha=g.sha(project), verifiedChannels=5, netCheck='MATCH',
                delta=[],geometry=geo,postSyncRecords='MATCH',matchingFills=2)


def evidence(f, stem):
    files = [f/(stem+'.'+ext) for ext in ('png','pdf') if (f/(stem+'.'+ext)).exists()]
    g.check(len(files)==1, 'NEED_ONE '+stem)
    x = files[0]
    g.require(x)
    sig = b'%PDF-' if x.suffix=='.pdf' else bytes.fromhex('89504e470d0a1a0a')
    g.check(x.stat().st_size>200 and x.read_bytes().startswith(sig), 'FORMAT '+x.name)
    return g.sha(x)


def declarations(f, second):
    path = f/'rounds.txt'
    g.require(path)
    lines = path.read_text(encoding='utf-8-sig').strip().splitlines()
    data = g.unique(line.split('=',1) for line in lines)
    fields = ['full','checks','errors','warnings','unrouted','netMismatch']
    g.check(set(data)=={k+str(i) for i in (1,2) for k in fields}|{'silk','saved','closedBoth','reopenedBoth'},
            'FORM_KEYS')
    g.check(data['silk']=='YES','CHECK_SILK')
    if second:
        g.check(all(data[k]=='YES' for k in ('saved','closedBoth','reopenedBoth')), 'REOPEN_NOT_CONFIRMED')
    images = []
    for n in ('1','2') if second else ('1',):
        images.append(evidence(f,'drc'+n))
        g.check(data['full'+n]=='YES', 'FULL_DRC_REQUIRED '+n)
        g.check(data['checks'+n] in ('126','UNKNOWN'), 'CHECK_COUNT '+n)
        if data['checks'+n]=='126':
            evidence(f,'scope'+n)
        g.check(all(data[k+n]=='0' for k in fields[2:]), 'NONZERO_OR_UNKNOWN '+n)
    g.check(len(set(images))==len(images),'DUPLICATE_DRC_EVIDENCE')
    return {k:v for k,v in data.items() if second or k.endswith('1') or k=='silk'}


def review(base,f,action):
    r = dict(decision='BLOCKED', release=False, nativeDRC='UNVERIFIED', issues=[], phase=action,
             operatorCount='UNVERIFIED', priorR1a='BLOCKED', directImport='CHANNEL_MISSING')
    try:
        for file in f.iterdir():
            g.check(file.name in ALLOWED,'UNEXPECTED '+file.name)
            g.require(file)
        r['files'] = {p.name:g.sha(p) for p in sorted(f.iterdir())}
        r['current'] = snapshot(base,f/'current.epro2',f/'schematic.enet')
        if action=='resume':
            r['decision']='SYNCED_SNAPSHOT_MATCH_RUN_DRC1'
            return r
        r['operator'] = declarations(f,action=='check')
        if action=='first':
            r['decision']='DRC1_ZERO_REPORTED_REOPEN_ONLY'
            return r
        r['reopen'] = snapshot(base,f/'after.epro2',f/'reopen.enet')
        r['bom'] = g.final_exports(base,f)
        g.require(f/'01_review.txt')
        g.check((f/'01_review.txt').read_bytes().strip()!=(base/'01_review.txt').read_bytes().strip(),'EMPTY_REVIEW')
        r['operatorCount'] = ('UNKNOWN' if 'UNKNOWN' in r['operator'].values() else '126_REPORTED')
        r['decision'] = ('FILES_MATCH_PENDING_COUNT_EVIDENCE' if r['operatorCount']=='UNKNOWN' else g.PENDING)
    except Exception as exc:
        r['issues'].append(type(exc).__name__+' '+str(exc)[:200])
    return r

def main(base,action):
    g.check(action in [*STEPS,'init','pack'],'UNKNOWN_ACTION')
    subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
    f=base/'return813R1b'
    if action=='init':
        f.mkdir()
        for name in ('01_review.txt','rounds.txt'):
            shutil.copyfile(base/name,f/name)
        print('READY ALREADY SYNCED R1 ONLY',g.NAME)
        return 0
    g.check(f.is_dir() and not f.is_symlink(),'NEED_INIT')
    r=review(base,f,'check' if action=='pack' else action)
    print(json.dumps({k:v for k,v in r.items() if k not in ('files','observed')},ensure_ascii=False,indent=2))
    if action=='pack':
        dest=base/'Muse_return_S813R1b.zip'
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
