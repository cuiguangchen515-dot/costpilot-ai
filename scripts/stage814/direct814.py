"""Read-only S8.14 gate for three isolated LDO imports. Never call EDA or synthesize channels."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage813r1a'))
from diagnosis import g, fills, geometry_signature
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage813r1b'))
from continuation import declarations

ORDER='UVN'
STAGES=('direct','pour','first','finish')
BASE={'before.epro2','schematic.enet','pcb.enet'}
OTHER={'repoured.epro2','after.epro2','reopen.enet','bom.xlsx','rounds.txt','notes.txt'}
IMAGES={k+'.'+e for k in ('import','stop','drc1','drc2','scope1','scope2','silk') for e in ('pdf','png')}
ALLOWED=BASE|OTHER|IMAGES
MISSING='DIRECT_0_OF_5'
COMPLETE='FILES_MATCH_PENDING_WEB_REVIEW'
PENDING='FILES_MATCH_PENDING_COUNT_EVIDENCE'
check=g.check

def exports(base,folder,title):
    before=folder/'before.epro2'
    sch=folder/'schematic.enet'
    pcb=folder/'pcb.enet'
    for p in (before,sch,pcb):
        g.require(p)
    check(g.title(before)==title,'WRONG_TITLE')
    pid=g.fingerprint(sch)
    check(pid not in g.read(base/'old.json'),'HISTORICAL_PROJECT')
    check(g.fingerprint(pcb)==pid,'MIXED_PROJECT')
    check(g.net_profile(sch)['profile']=='SCH_FIELDS_PRESENT','SCH_EXPORT_REQUIRED')
    check(g.net_profile(pcb)['profile']=='PCB_LIKE','PCB_EXPORT_REQUIRED')
    return pid

def inspect(base,folder,title,r):
    r['projectHash']=exports(base,folder,title)
    before=folder/'before.epro2'
    sch,pcb=folder/'schematic.enet',folder/'pcb.enet'
    proof=base/'proof/LDO2'
    plan=g.read(proof/'routes.json')
    want=g.expected(plan['board'])
    d=g.native(before)
    board=g.pcb_of(d)
    table=g.attrs(board)
    links=g.facts(d)
    en,ep=g.parts(sch),g.parts(pcb)
    check(set(en)==set(ep)==g.REFS,'REF_SET')
    r['channels']={ref:{'source':en[ref].get(g.CHANNEL),'native':x['channel'],
                          'pcbExport':ep[ref].get(g.CHANNEL),'customField':x['custom']} for ref,x in links.items()}
    check(g.board_map(d)==want and len(want)==12,'PADS')
    for p in (sch,pcb):
        raw=g.read(p)['components']
        check(len(raw)==5 and all(i and v['props'].get(g.KEY)==i for i,v in raw.items()),'ENET_IDS')
        check(g.compare('LDO2',before,p,pin_map=want)['netCheck']=='MATCH','NETS '+p.name)
    rails=g.rail_map(proof,want)
    check(len(rails)==12 and len(g.check_symbols(before,sch,rails=rails))==5,'SYMBOL')
    expect=g.unique((a['ref'],a) for a in plan['board']['parts'])
    for ref,x in links.items():
        c,attrs=table[ref]
        a,b=en[ref],ep[ref]
        check(all(x[k] for k in ('uidMatch','deviceMatch','symbolLinked','footprintLinked')),'LINK '+ref)
        check(not x['custom'] and 'Datasheet' not in attrs,'CUSTOM_OR_DATASHEET '+ref)
        check(c['attrs'][g.KEY]==a[g.KEY]==b[g.KEY],'UID '+ref)
        check(all(a[k]==b[k]==attrs[k] for k in ('Name','Device','Footprint','Nominal','Supplier')),'ATTR '+ref)
        check(a['Value']==b['Value']==expect[ref]['mpn'] and a['Supplier']==expect[ref]['supplier']
              and a['Nominal']==expect[ref]['value'],'MPN '+ref)
        check(a['Add into BOM']==a['Convert to PCB']=='yes','FLAGS '+ref)
        check(re.fullmatch(r'\$1ie[0-9]+',a[g.CHANNEL]),'CHANNEL_FORMAT '+ref)
        check((b.get(g.CHANNEL) or '')==(x['channel'] or ''),'PCB_EXPORT '+ref)
    check(len({a[g.CHANNEL] for a in en.values()})==5,'DUPLICATE_CHANNEL')
    n=sum(x['channel']==en[k][g.CHANNEL] for k,x in links.items())
    r.update(directMatches=n,pins=12,netCheck='MATCH',delta=g.delta(board,en))
    if all(x['channel'] in ('',None) for x in links.values()):
        check(sorted(r['delta'])==[['修改属性',k+':通道ID','',en[k][g.CHANNEL]] for k in sorted(en)],'OTHER_DIFF')
        return False
    check(n==5 and r['delta']==[],'PARTIAL_OR_WRONG_CHANNELS')
    r['geometry']=g.geometry(d,plan,en,filled=None)
    return True

def verify_case(base,folder,title,stage,r):
    if not inspect(base,folder,title,r):
        check(not any((folder/k).exists() for k in ('repoured.epro2','after.epro2','reopen.enet','bom.xlsx')),'ACTIVITY_AFTER_MISS')
        check((folder/'rounds.txt').read_bytes()==(base/'rounds.txt').read_bytes(),'FORM_AFTER_MISS')
        check(not any(p.stem.startswith(('drc','scope')) for p in folder.iterdir()),'DRC_AFTER_MISS')
        return MISSING
    if stage=='direct':
        return 'DIRECT_5_OF_5_REPOUR_ONLY'
    src,sch=folder/'before.epro2',folder/'schematic.enet'
    rep=folder/'repoured.epro2'
    r['pour']=g.post(base,src,rep,sch,True)
    paths=fills(rep)
    check(len(paths)==2,'MISSING_GND')
    if stage=='pour':
        return 'TWO_FILLS_RUN_DRC1'
    r['operator']=declarations(folder,stage=='finish')
    if stage=='first':
        return 'DRC1_REPORTED_REOPEN_ONLY'
    after=folder/'after.epro2'
    r['reopen']=g.post(base,src,after,sch,True)
    check(fills(after)==paths,'FILL_CHANGED')
    r['bom']=g.final_exports(base,folder)
    return PENDING if 'UNKNOWN' in r['operator'].values() else COMPLETE

def inventory(root):
    check(root.is_dir() and not root.is_symlink(),'NEED_INIT')
    check({p.name for p in root.iterdir()}==set(ORDER)|{'01_review.txt'},'RETURN_LAYOUT')
    g.require(root/'01_review.txt')
    files={'01_review.txt':g.sha(root/'01_review.txt')}
    for c in ORDER:
        f=root/c
        check(f.is_dir() and not f.is_symlink(),'CASE_DIR')
        for x in sorted(f.iterdir()):
            check(x.name in ALLOWED,'UNEXPECTED '+x.name)
            g.require(x)
            files[c+'/'+x.name]=g.sha(x)
    return files

def evaluate(base,root,files,target=None,stage='finish'):
    r=dict(decision='BLOCKED',release=False,nativeDRC='UNVERIFIED',issues=[],files=files,
           cases={k:dict(outcome='NOT_RUN') for k in ORDER})
    active=[k for k in ORDER if any(n.startswith(k+'/') and n!=k+'/rounds.txt' for n in files)
            or files.get(k+'/rounds.txt')!=g.sha(base/'rounds.txt')]
    try:
        check(active and active==list(ORDER[:len(active)]),'NO_TRIAL_OR_ORDER')
        if target:
            check(active[-1]==target,'WRONG_ACTIVE_CASE')
        ids=set()
        for c in active:
            sub=r['cases'][c]
            sub.update(outcome='BLOCKED')
            item=g.read(base/'trials.json')[c]
            check(g.sha(base/'projects'/item['file'])==item['sha256'],'INPUT')
            result=verify_case(base,root/c,Path(item['file']).stem,stage if c==active[-1] else 'direct',sub)
            check(sub['projectHash'] not in ids,'DUPLICATE_PROJECT')
            ids.add(sub['projectHash'])
            sub['outcome']=result
            check(c==active[-1] or result==MISSING,'STOP_AFTER_HIT')
        if not target:
            check((root/'01_review.txt').read_bytes().strip()!=(base/'01_review.txt').read_bytes().strip(),'REVIEW_REQUIRED')
        if result==MISSING:
            if target and len(active)<len(ORDER):
                r['decision']='DIRECT_0_OF_5_NEXT_'+ORDER[len(active)]
            else:
                r['issues'].append('DIRECT_CHANNEL_MISSING')
        else:
            r['decision']=result
    except Exception as exc:
        r['issues'].append(type(exc).__name__+' '+str(exc)[:180])
    return r

def pack(base,root,r):
    dest=base/'Muse_return_S814.zip'
    check(not dest.exists() and not dest.is_symlink(),'OUTPUT_EXISTS')
    check(inventory(root)==r['files'],'CHANGED')
    data={n:(root/n).read_bytes() for n in r['files']}
    sha=lambda v:hashlib.sha256(v).hexdigest()
    check({n:sha(v) for n,v in data.items()}==r['files'],'RACE')
    data['check.json']=json.dumps(r,ensure_ascii=False,indent=2).encode()
    data['SHA256SUMS.txt']=''.join(sha(v)+'  '+k+'\n' for k,v in data.items()).encode()
    with zipfile.ZipFile(dest,'x',8) as z:
        for k,v in data.items():
            z.writestr(k,v)
    with zipfile.ZipFile(dest) as z:
        check(z.testzip() is None,'CRC')
    print(dest.name,dest.stat().st_size,g.sha(dest))

def main(base,args):
    subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
    root=base/'return814'
    if args==['init']:
        root.mkdir()
        shutil.copyfile(base/'01_review.txt',root/'01_review.txt')
        for c in ORDER:
            (root/c).mkdir()
            shutil.copyfile(base/'rounds.txt',root/c/'rounds.txt')
        print('READY U ONLY')
        return 0
    check(args==['pack'] or len(args)==2 and args[0] in STAGES and args[1] in list(ORDER),'COMMAND')
    r=evaluate(base,root,inventory(root),*([args[1],args[0]] if len(args)==2 else []))
    print(json.dumps({k:v for k,v in r.items() if k!='files'},ensure_ascii=False,indent=2))
    if args==['pack']:
        pack(base,root,r)
    return 2 if r['issues'] else 0
