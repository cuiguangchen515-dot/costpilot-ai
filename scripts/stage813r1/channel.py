"""One isolated KiCad LDO import. Read files only, never invoke the editor or author a channel."""
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'stage86'))
from native86 import (attrs, bom, check, check_symbols, compare, delta, docs, expected,
                      fingerprint, geometry, items, net_profile, page, parts, pcb_of,
                      rail_map, read, sha, title, unique)
from gate import xlsx
from extract import split_record

NAME='CP813R1_LDO_401c4c4c'
INPUT_SHA='0fd19e992f4e5c3001fcba233cbdd90a0276776ca07c7fa8efbfd2ce441a3660'
PHYSICAL='d2eabb663449f1f81727e3730d786bcd6e7e8072b601fd7c677d9fef7c9f2bd0'
REFS={'C1','C2','J1','J2','U1'}
CHANNEL='Channel ID'
KEY='Unique ID'
READY='PREVIEW_MATCH_5_CHANNELS_ONLY'
PENDING='FILES_MATCH_PENDING_WEB_REVIEW'
ALLOWED={'before.epro2','schematic.enet','pcb.enet','changes.csv','synced.epro2','after.epro2',
         'reopen.enet','bom.xlsx','01_review.txt','notes.txt','wrong-scope.enet','wrong-scope.xlsx'}
ALLOWED.update(f'{k}.{e}' for k in ('import','preview','baseline','drc1','drc2','drc') for e in ('png','pdf'))

def require(p):
    check(p.is_file() and not p.is_symlink() and not p.parent.is_symlink() and
          0<p.stat().st_size<=32_000_000,'MISSING_OR_INVALID '+p.name)

def native(path):
    require(path)
    with zipfile.ZipFile(path) as z:
        check(len(z.namelist())==len(set(z.namelist())) and
              sum(x.file_size for x in z.infolist())<=64_000_000 and
              z.testzip() is None,'BAD_PROJECT')
    return docs(path)

def physical(p):
    # Frozen only for the 5-part LDO. Same record digest on S8.5 A and all three S8.13 controls.
    rows=sorted((k,i,json.dumps(v,sort_keys=True)) for k,i,v in p
                if k in ('LINE','VIA','POLY','LAYER_PHYS','POUR','NET','PAD_NET')
                or k=='ATTR' and v.get('key')=='Designator')
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

def sources(d):
    s=page(d)
    rows={}
    for oid,component in items(s,'COMPONENT'):
        values=unique((v['key'],v.get('value')) for _,v in items(s,'ATTR') if v.get('parentId')==oid)
        ref=values.get('Designator')
        if ref in REFS:
            check(ref not in rows and values.get(KEY) and component['attrs'].get(KEY)==values[KEY],
                  'SCH_UID '+ref)
            rows[ref]=values
    check(set(rows)==REFS,'SCH_REF_SET')
    return rows

def facts(d):
    pc=pcb_of(d)
    table=attrs(pc)
    sch=sources(d)
    check(set(table)==REFS,'PCB_REF_SET')
    rows={}
    for r,(c,a) in sorted(table.items()):
        uid=c['attrs'].get(KEY)
        binding,=items(d['DEVICE',a['Device']],'META')
        lib=binding[1]['attributes']
        rows[r]=dict(uidMatch=uid==sch[r][KEY],deviceMatch=a['Device']==sch[r]['Device'],
            symbolLinked=lib.get('Symbol')==sch[r].get('Symbol') and ('SYMBOL',sch[r].get('Symbol')) in d,
            footprintLinked=lib.get('Footprint')==a.get('Footprint') and ('FOOTPRINT',a.get('Footprint')) in d,
            channel=c['attrs'].get(CHANNEL),custom=CHANNEL in a)
    return rows

def board_map(d):
    pc=pcb_of(d)
    keys=unique((i,v['value']) for _,v in items(pc,'ATTR') if v['key']=='Designator'
                for i in [v['parentId']])
    pads={r:unique((v['num'],pid) for pid,v in items(d['FOOTPRINT',a['Footprint']],'PAD'))
          for r,(_,a) in attrs(pc).items()}
    pairs=[]
    for code,v in items(pc,'PAD_NET'):
        kind,parent,num,uid=json.loads(code)
        r=keys[parent]
        check(kind=='PAD_NET' and pads[r].pop(num)==uid,'PAD_PRIMITIVE '+r)
        pairs.append((r+'.'+num,v['padNet']))
    check(not any(pads.values()),'MISSING_PAD')
    return unique(pairs)

def baseline(base,project,sch_file,pcb_file):
    proof=base/'proof/LDO2'
    plan=read(proof/'routes.json')
    want=expected(plan['board'])
    d=native(project)
    pc=pcb_of(d)
    check(board_map(d)==want and len(want)==12,'PAD_MAP')
    check(physical(pc)==PHYSICAL,'PHYSICAL_DIFF')
    table=attrs(pc)
    bindings=facts(d)
    for ref,x in bindings.items():
        check(all(x[k] for k in ('uidMatch','deviceMatch','symbolLinked','footprintLinked')),'LINK '+ref)
        check(not x['custom'],'CUSTOM_FIELD '+ref)
    require(sch_file);require(pcb_file)
    check(net_profile(sch_file)['profile']=='SCH_FIELDS_PRESENT','NEED_SCHEMATIC_ENET')
    check(net_profile(pcb_file)['profile']=='PCB_LIKE','NEED_PCB_ENET')
    pid=fingerprint(sch_file)
    check(pid==fingerprint(pcb_file),'MIXED_PROJECT')
    for net in (sch_file,pcb_file):
        raw=read(net)['components']
        check(len(raw)==5 and all(i and v['props'].get(KEY)==i for i,v in raw.items()),'ENET_UID')
        check(compare('LDO2',project,net,pin_map=want)['netCheck']=='MATCH','NET_DIFF '+net.name)
    rails=rail_map(proof,want)
    check(len(rails)==12 and len(check_symbols(project,sch_file,rails=rails))==5,'SYMBOL_OR_RAIL')
    sch,pcb=parts(sch_file),parts(pcb_file)
    ch={}
    components=unique((a['ref'],a) for a in plan['board']['parts'])
    for r,(c,t) in table.items():
        a,b=sch[r],pcb[r]
        check(c['attrs'][KEY]==a[KEY]==b[KEY],'SOURCE_ID '+r)
        check(all(a[k]==b[k]==t[k] for k in ('Name','Device','Footprint','Nominal','Supplier')),'PART '+r)
        check(a['Value']==b['Value']==components[r]['mpn'] and a['Supplier']==components[r]['supplier']
              and a['Nominal']==components[r]['value'],'MPN '+r)
        check(a['Add into BOM']==a['Convert to PCB']=='yes','SCH_FLAGS '+r)
        check((b.get(CHANNEL) or '')==(bindings[r]['channel'] or ''),'PCB_CHANNEL_EXPORT '+r)
        ch[r]=a[CHANNEL]
        check(isinstance(ch[r],str) and re.fullmatch(r'\$1ie[0-9]+',ch[r]),'CHANNEL_FORMAT '+r)
    check(len(set(ch.values()))==5,'SOURCE_CHANNEL_COLLISION')
    matched=sum(bindings[r]['channel']==ch[r] for r in REFS)
    check(matched==5 or all(bindings[r]['channel'] in (None,'') for r in REFS),'MIXED_OR_WRONG_CHANNEL')
    changes=delta(pc,sch)
    expected_rows=[['修改属性',r+':通道ID','',ch[r]] for r in sorted(REFS)] if matched==0 else []
    check(sorted(changes)==expected_rows,'UNEXPECTED_DELTA')
    return dict(sourceChannels=ch,directMatches=matched,projectHash=pid,
                pins=12,rails=12,symbols=5,sourceHash=sha(sch_file),pcbHash=sha(pcb_file),
                direct='CHANNEL_MISSING' if not matched else 'CHANNEL_MATCH_PENDING_REVIEW')

def preview(path,channels):
    require(path)
    check(path.stat().st_size<1_000_000,'CSV_SIZE')
    raw=path.read_bytes()
    text=raw.decode('utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig')
    table=list(csv.reader(io.StringIO(text),delimiter='\t',strict=True))
    check(table and table[0]==['变更','动作','对象','导入前','导入后'],'CSV_HEADER')
    chosen=[]
    ignored=0
    for line in table[1:]:
        if not line:continue
        check(len(line)>=5 and not any(line[5:]),'CSV_WIDTH')
        flag,op,target,old,new=line[:5]
        if not any(line[1:]):
            check(flag in REFS|{'Design Rule'},'UNKNOWN_SECTION')
        elif flag=='✓':
            chosen.append((op,target,old,new))
        else:
            # Previously observed incidental, unselected rule in the native preview export.
            check(line[:5]==['','新增设计规则','物理导线：copperThickness2oz','-','copperThickness2oz']
                  and ignored==0,'UNEXPECTED_UNSELECTED_ROW')
            ignored+=1
    check(set(channels)==REFS and len(set(channels.values()))==5,'SOURCE_SET')
    check(sorted(chosen)==sorted(('修改属性',r+':通道ID','',channels[r]) for r in REFS),'PREVIEW_NOT_EXACT')
    return dict(selected=5,unselectedRules=ignored,sha256=sha(path))

def preserved(path):
    # Keep the multiset of all document records, including empty bodies.
    rows=Counter()
    doc=None
    with zipfile.ZipFile(path) as z:
        entry,=[n for n in z.namelist() if n.endswith('.epru')]
        for line in z.read(entry).decode().splitlines():
            if not line.strip():continue
            h,v=split_record(line)
            head=json.loads(h,object_pairs_hook=unique)
            body=json.loads(v,object_pairs_hook=unique) if v else None
            kind=head['type']
            if kind=='DOCHEAD':
                doc=(body['docType'],body['uuid'])
                rows[doc,'DOCHEAD']+=1
                continue
            if doc[0]=='PCB':
                if kind=='POURED':continue
                if kind=='COMPONENT':body['attrs'].pop(CHANNEL,None)
                if kind=='ACTIVE_LAYER' and body in ({'layerId':1},{'layerId':2}):body={'layerId':'top_or_bottom'}
            rows[doc,kind,head.get('id'),bool(v),json.dumps(body,sort_keys=True,allow_nan=False)]+=1
    return rows

def post(base,src,path,sch_file,filled):
    d=native(path)
    check(title(src)==title(path),'WRONG_TITLE')
    old,new=preserved(src),preserved(path)
    drift=sorted({x[0][0]+'.'+x[1] for x in (old-new)+(new-old)})
    check(not drift,'DRIFT '+','.join(drift[:10]))
    plan=read(base/'proof/LDO2/routes.json')
    b=parts(sch_file)
    g=geometry(d,plan,b,filled=filled)
    check(not delta(pcb_of(d),b),'UNRESOLVED_DELTA')
    check(board_map(d)==expected(plan['board']),'PAD_CHANGED')
    return dict(verifiedChannels=5,geometry=g,records=sum(old.values()),sha256=sha(path))

def final_exports(base,f):
    p=f/'reopen.enet'
    require(p);require(f/'bom.xlsx')
    check(net_profile(p)['profile']=='SCH_FIELDS_PRESENT','REOPEN_SCOPE')
    sch=f/'schematic.enet'
    check(fingerprint(sch)==fingerprint(p),'REOPEN_ID')
    check(parts(p)==parts(sch),'REOPEN_BINDING')
    plan=read(base/'proof/LDO2/routes.json')
    check(compare('LDO2',f/'after.epro2',p,pin_map=expected(plan['board']))['netCheck']=='MATCH','REOPEN_NET')
    return bom(f/'bom.xlsx',plan['board'],parts(p))

def diagnostic(f):
    """Independent counts even when a capture has the wrong document scope."""
    data={}
    for name in ('before.epro2','synced.epro2','after.epro2'):
        if not (f/name).is_file():continue
        try:
            d=native(f/name)
            table=facts(d)
            data[name]=dict(links=table,channels=sum(bool(v['channel']) for v in table.values()),
                            pins=board_map(d),geometryKnown=physical(pcb_of(d))==PHYSICAL,
                            fills=len(items(pcb_of(d),'POURED')))
        except Exception as err:data[name]=type(err).__name__+' '+str(err)[:120]
    for name in ('schematic.enet','wrong-scope.enet','pcb.enet','reopen.enet'):
        if (f/name).is_file():
            try:data[name]=net_profile(f/name)
            except Exception as err:data[name]=type(err).__name__
    if (f/'bom.xlsx').is_file():
        try:data['convertMissing']=[v.get('Designator') for v in xlsx(f/'bom.xlsx') if not v.get('Convert to PCB')]
        except Exception as err:data['bomReadError']=type(err).__name__
    return data

def evaluate(base,f,stage):
    report=dict(release=False,nativeDRC='UNKNOWN',decision='BLOCKED',phase=stage,issues=[])
    try:
        check(f.is_dir() and not f.is_symlink(),'RUN_INIT')
        for p in f.iterdir():
            check(p.name in ALLOWED,'UNEXPECTED_FILE '+p.name)
            require(p)
        report['evidence']={p.name:sha(p) for p in sorted(f.iterdir())}
        report['observed']=diagnostic(f)
        src=f/'before.epro2'
        net=f/'schematic.enet'
        require(src)
        check(title(src)==NAME,'TITLE')
        r=report['import']=baseline(base,src,net,f/'pcb.enet')
        check(r['projectHash'] not in read(base/'old.json'),'HISTORICAL_PROJECT')
        direct=r['directMatches']==5
        if stage=='source':
            report['decision']='DIRECT_MATCH_NO_SYNC' if direct else 'SOURCE_MATCH_PREVIEW_ONLY'
            return report
        if not direct:
            report['preview']=preview(f/'changes.csv',r['sourceChannels'])
            if stage=='preview':
                report['decision']=READY
                return report
            report['synced']=post(base,src,f/'synced.epro2',net,None)
            if stage=='applied':
                report['decision']='SYNC_MATCH_5_OF_5'
                return report
        else:
            check(stage=='check' and not any((f/n).exists() for n in ('changes.csv','synced.epro2')),
                  'DIRECT_MATCH_SKIP_SYNC')
        report['reopen']=post(base,src,f/'after.epro2',net,True)
        report['bom']=final_exports(base,f)
        require(f/'01_review.txt')
        check((f/'01_review.txt').read_bytes().strip()!=(base/'01_review.txt').read_bytes().strip(),'NOTES_NOT_FILLED')
        report['decision']=PENDING
    except Exception as exc:
        report['issues'].append(type(exc).__name__+' '+str(exc)[:200])
    return report

def main(base,action):
    import shutil,subprocess
    check(action in ('init','source','preview','applied','check','pack'),'UNKNOWN_ACTION')
    subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
    check(sha(base/'projects'/(NAME+'.zip'))==INPUT_SHA,'CHANGED_KICAD')
    f=base/'return813R1'
    if action=='init':
        f.mkdir()
        shutil.copyfile(base/'01_review.txt',f/'01_review.txt')
        print('READY',NAME,'one isolated import, release=false')
        return 0
    check(f.is_dir() and not f.is_symlink(),'NEED_INIT')
    r=evaluate(base,f,'check' if action=='pack' else action)
    print(json.dumps({k:v for k,v in r.items() if k not in ('observed','evidence')},ensure_ascii=False,indent=2))
    if action=='pack':
        dest=base/'Muse_return_S813R1.zip'
        check(not dest.exists(),'OUTPUT_EXISTS')
        data={}
        for p in sorted(f.iterdir()):
            check(p.name in ALLOWED,'UNEXPECTED_FILE '+p.name)
            require(p)
            data[p.name]=p.read_bytes()
        check({n:hashlib.sha256(v).hexdigest() for n,v in data.items()}==r.get('evidence'),'CHANGED_DURING_PACK')
        data['check.json']=json.dumps(r,indent=2,ensure_ascii=False).encode()
        data['SHA256SUMS.txt']=''.join(hashlib.sha256(v).hexdigest()+'  '+n+'\n' for n,v in data.items()).encode()
        with zipfile.ZipFile(dest,'x',8) as z:
            for n,v in data.items():z.writestr(n,v)
        with zipfile.ZipFile(dest) as z:check(z.testzip() is None,'CRC')
        print(dest.name,dest.stat().st_size,sha(dest))
    return 2 if r['issues'] else 0
