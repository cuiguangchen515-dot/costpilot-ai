"""Read-only direct-import comparison. No calls to the editor, no project writer."""
import sys,hashlib,json,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage85'))
from gate import observe,inspect_pair,unique,parts,bom,attrs,docs,items,pcb_of,read,check,fingerprint,sha
from matrix import TRIALS,name,verify
REQUIRED=('before.epro2','after.epro2','schematic.enet','bom.xlsx')
OPTIONAL=('pcb.enet','drc1.png','drc2.png','drc1.pdf','drc2.pdf','detail.png','detail.pdf','import.png','import.pdf','notes.txt')
def valid(p):
    return p.is_file() and not p.is_symlink() and not p.parent.is_symlink() and 0<p.stat().st_size<20_000_000
def board_net(f,sheet):
    raw=json.loads((f/'pcb.enet').read_bytes(),object_pairs_hook=unique)
    sch=json.loads(sheet.read_bytes(),object_pairs_hook=unique)
    check(raw.get('projectId')==sch.get('projectId') and raw.get('projectId'),'PCB_EXPORT_PROJECT')
    def tab(d):return unique((c['props']['Designator'],c) for c in d['components'].values())
    a,b=tab(sch),tab(raw)
    check(set(a)==set(b) and all('footprintAttrKeys' in c for c in b.values()),'PCB_EXPORT_PROFILE')
    def pins(c):return {i:v['net'] for i,v in c['pinInfoMap'].items()}
    return {r:dict(pinMatch=pins(a[r])==pins(b[r]),
             changedKeys=sorted(k for k in set(a[r]['props'])|set(b[r]['props']) if a[r]['props'].get(k)!=b[r]['props'].get(k)),
             pcbChannel=b[r]['props'].get('Channel ID')) for r in sorted(a)}
def evaluate(base,f,trial):
    r=dict(trial=trial,issues=[],release=False,nativeDRC='UNKNOWN',decision='BLOCKED',sha256={})
    issues=r['issues']
    def attempt(label,fn):
        try:return fn()
        except Exception as exc:issues.append(label+' '+type(exc).__name__+' '+str(exc)[:150])
    for fn in REQUIRED+OPTIONAL:
        p=f/fn
        if valid(p):r['sha256'][fn]=sha(p)
        elif fn in REQUIRED or p.exists():issues.append('MISSING_OR_INVALID '+fn)
    en=f/'schematic.enet'
    if valid(en):
        pid=attempt('PROJECT',lambda:fingerprint(en))
        r['projectHash']=pid
        if pid in read(base/'old.json'):issues.append('HISTORICAL_PROJECT')
        if valid(f/'pcb.enet'):
            r['pcbExport']=attempt('OPTIONAL_PCB',lambda:board_net(f,en))
            if r['pcbExport'] and not all(v['pinMatch'] for v in r['pcbExport'].values()):issues.append('PCB_EXPORT_PINS')
    if not all(valid(f/p) for p in REQUIRED):return r
    g=observe(base,'LDO2',f,trial=trial,title_prefix=name(trial))
    r['fileCheck']=g
    issues.extend(g['issues'])
    attempt('PAIR',lambda:inspect_pair(f,r,issues,{}))
    if r.get('globalSymbols'):issues.append('GLOBAL_SYMBOL')
    if r.get('nativeChannelMatches')!=5:issues.append('CHANNELS_INCOMPLETE')
    if g.get('evidence',{}).get('netCheck')!='MATCH' or g.get('railCount')!=12:issues.append('NET_OR_RAIL')
    r['bom']=attempt('BOM',lambda:bom(f/'bom.xlsx',read(base/'proof/LDO2/routes.json')['board'],parts(en)))
    def links():
        d=docs(f/'after.epro2');p=pcb_of(d)
        refs=unique((v['parentId'],v['value']) for _,v in items(p,'ATTR') if v['key']=='Designator')
        pads={ref:unique((v['num'],i) for i,v in items(d['FOOTPRINT',fields['Footprint']],'PAD')) for ref,(_,fields) in attrs(p).items()}
        check(sum(map(len,pads.values()))==12,'FP_PADS')
        for i,data in items(p,'PAD_NET'):
            tag,key,num,uid=json.loads(i)
            check(tag=='PAD_NET' and pads[refs[key]].pop(num)==uid,'PAD_ID')
        check(not any(pads.values()),'UNLINKED')
        return 12
    r['padLinks']=attempt('LINK',links)
    if not issues:r['decision']='FILES_MATCH_PENDING_WEB_REVIEW'
    return r
def batch(base,root):
    check(not root.is_symlink(),'FOLDER_LINK')
    out={t:evaluate(base,root/t,t) for t in TRIALS}
    ids=[r.get('projectHash') for r in out.values()]
    for t,r in out.items():
        if r.get('projectHash') and ids.count(r['projectHash'])>1:
            r['issues'].append('DUPLICATE_PROJECT')
            r['decision']='BLOCKED'
        print(t,r['decision'],'channels',r.get('nativeChannelMatches','?'),'/5',r['issues'])
    review=root/'01_review.txt'
    notes=valid(review) and review.read_bytes().strip() not in (b'',(base/'01_review.txt').read_bytes().strip())
    return dict(groups=out,reviewEdited=notes,release=False,nativeDRC='UNKNOWN',
        decision='FILES_MATCH_PENDING_WEB_REVIEW' if notes and not any(r['issues'] for r in out.values()) else 'BLOCKED')
def main(base,command):
    import shutil,subprocess
    root=base/'return813'
    if command=='init':
        subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
        verify(base)
        root.mkdir()
        for t in TRIALS:(root/t).mkdir()
        shutil.copyfile(base/'01_review.txt',root/'01_review.txt')
        print('INPUTS_MATCH  ready, offline only so far')
        return 0
    check(command in ('pack','check'),'USAGE init | check | pack')
    check(root.is_dir() and not root.is_symlink(),'NEED_RETURN_FOLDER')
    result=batch(base,root)
    if command=='pack':
        dest=base/'Muse_return_S813.zip'
        check(not dest.exists(),'EXISTING_RETURN_ZIP')
        files=[p for p in root.rglob('*') if p.is_file() or p.is_symlink()]
        allowed={'01_review.txt'}|{t+'/'+key for t in TRIALS for key in REQUIRED+OPTIONAL}
        for p in files:
            n=p.relative_to(root).as_posix()
            check(n in allowed and valid(p),'UNEXPECTED_OR_INVALID_FILE '+n)
        with zipfile.ZipFile(dest,'x',8) as z:
            for p in sorted(files):z.write(p,p.relative_to(root).as_posix())
            z.writestr('check.json',json.dumps(result,ensure_ascii=False,indent=2))
        with zipfile.ZipFile(dest) as z:check(z.testzip() is None,'CRC')
        print(dest.name,sha(dest))
    print(result['decision'],'release=false')
    return 2 if result['decision']=='BLOCKED' else 0
