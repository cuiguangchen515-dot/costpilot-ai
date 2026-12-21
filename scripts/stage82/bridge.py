"""S8.2: inspect a private export; optionally create a distinct review-only candidate.
No EDA APIs, remote calls, file replacement, routing changes, or release decisions.
"""
from pathlib import Path
import argparse,csv,hashlib,io,json,sys,zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'stage7'))
from web73 import delta,check73,attrs,parts,pcb_of,docs,items,props,unique,check,pins,sha
from extract import split_record
from audit7 import contract

def dump(v):
    return json.dumps(v,ensure_ascii=False,separators=(',',':'))

def reference(folder,n,tier):
    check(n in contract and tier in ('direct','standard','guard'),'CASE')
    d=json.loads((folder/'routes.json').read_bytes())
    b=d['board']
    check(b['name']==n and b['policy']==tier and not d['release'],'REFERENCE')
    want=pins(n)
    if tier=='guard':want.update({'TVS1.1':want['J1.1'],'TVS1.2':'GND'})
    check(unique((p['ref']+'.'+a['id'],a['net']) for p in b['parts'] for a in p['pads'])==want,'REFERENCE_PINS')
    check({k:p['net'] for k,p in d['pads'].items()}==want,'REFERENCE_PADS')
    refs=unique((p['ref'],p) for p in b['parts'])
    dnp={r for r,p in refs.items() if p.get('dnp')}
    check(dnp=={r for r in refs if tier=='direct' and r.startswith('J')},'DNP_SET')
    if tier=='guard':
        check(refs['TVS1']['mpn']=='PESD5V0S1BA' and refs['TVS1']['footprint']=='S8_SOD323','TVS')
    for f,key in [('Fitted_BOM.csv','MPN'),('Fitted_CPL.csv','Val')]:
        with (folder/f).open(encoding='utf-8-sig',newline='') as stream:
            check(unique((r['Ref'],r[key]) for r in csv.DictReader(stream))==
                  {r:p['mpn'] for r,p in refs.items() if r not in dnp},'FIT_TABLE')
    return want,dnp

def net_profile(path):
    """Describe observed fields. The export tab itself cannot be proven from a file."""
    data=json.loads(path.read_bytes(),object_pairs_hook=unique)
    rows=list(data['components'].values())
    check(rows,'EMPTY_NETLIST')
    def missing(key):
        return sorted(c['props']['Designator'] for c in rows if not str(c['props'].get(key) or '').strip())
    symbols,channels=missing('Symbol'),missing('Channel ID')
    footprints=sum('footprintAttrKeys' in c for c in rows)
    profile='INCOMPLETE_OR_MIXED'
    if footprints==len(rows) and len(symbols)==len(rows):
        profile='PCB_LIKE'
    elif not footprints and not symbols and not channels:
        profile='SCH_FIELDS_PRESENT'
    return dict(profile=profile,components=len(rows),footprintAttrRows=footprints,
                missingSymbols=symbols,missingChannels=channels)

def check_symbols(pro,net,*,rails=None):
    rails=rails or {}
    seen=set()
    data=docs(pro)
    page,=[d for (k,_),d in data.items() if k=='SCH_PAGE']
    en=parts(net);report={}
    for i,_ in items(page,'COMPONENT'):
        a=unique((v['key'],v.get('value')) for _,v in items(page,'ATTR') if v.get('parentId')==i)
        ref=a.get('Designator')
        if not ref:continue
        sid=a.get('Symbol');device=a.get('Device')
        meta,=items(data['DEVICE',device],'META')
        binding=meta[1]['attributes']
        check(sid and sid==binding.get('Symbol') and ('SYMBOL',sid) in data,'SCH_DEVICE_SYMBOL '+ref)
        if ref in rails:
            name,x,y=rails[ref]
            check(ref not in seen and ref not in en and ref not in attrs(pcb_of(data)),'RAIL_AS_PART '+ref)
            check(not a.get('Footprint') and not binding.get('Footprint') and not a.get('Unique ID'),'RAIL_LINK '+ref)
            check(a['Name']==a['Value']==binding['Name']==binding['Value']==name and binding['Designator']=='#PWR?','RAIL_NAME '+ref)
            row=dict(items(page,'COMPONENT'))[i]
            check(abs(row['x']*.254-x)<.001 and abs(row['y']*.254-y)<.001,'RAIL_POSITION '+ref)
            symbol=data['SYMBOL',sid]
            (pin,body),=items(symbol,'PIN')
            fields=unique((v['key'],v.get('value')) for _,v in items(symbol,'ATTR') if v.get('parentId')==pin)
            check(body['length']==0 and body['x']==body['y']==0 and fields.get('Pin Type')=='Power' and
                  fields.get('Pin Number')=='1' and fields.get('Pin Name')==name,'RAIL_PIN '+ref)
            seen.add(ref)
            continue
        check(ref in en,'UNEXPECTED_COMPONENT '+ref)
        check(a['Value']==binding['Value']==en[ref]['Value'],'DEVICE_VALUE '+ref)
        check(a['Name']==binding['Name'],'DEVICE_NAME '+ref)
        if en[ref].get('Symbol'):
            check(en[ref]['Symbol']==sid and a['Name']==en[ref]['Name'],'SCH_NETLIST_BINDING '+ref)
        check(a['Nominal']==binding['Nominal'] and a['Supplier']==binding['Supplier'],'DEVICE_FIELDS '+ref)
        check(ref not in report,'DUPLICATE_PART')
        report[ref]=dict(symbol=sid,device=device,value=a['Value'],nominal=a['Nominal'])
    check(seen==set(rails),'RAIL_COVERAGE')
    check(set(report)==set(en),'SYMBOL_COVERAGE')
    return report

def inspect(folder,n,tier,pro,net):
    want,dnp=reference(folder,n,tier)
    profile=net_profile(net)
    check(profile['profile']=='SCH_FIELDS_PRESENT','SCHEMATIC_ENET_REQUIRED '+profile['profile'])
    check_symbols(pro,net)
    report=check73(n,folder,pro,net,pin_map=want)
    issues=report['issues']
    en=parts(net)
    flags={r:x.get('Add into BOM') for r,x in en.items()}
    for r,x in en.items():
        if x.get('Convert to PCB')!='yes':issues.append('PCB_FLAG_'+r)
        if flags[r] not in ('yes','no'):issues.append('BOM_UNKNOWN_'+r)
        elif flags[r]!=('no' if r in dnp else 'yes'):issues.append('BOM_FLAG_'+r)
    raw=docs(pro)
    for r,x in en.items():
        dev,=items(raw['DEVICE',x['Device']],'META')
        if dev[1]['attributes'].get('Add into BOM')!=flags[r]:
            issues.append('DEVICE_BOM_CONFLICT_'+r)
    if report['netCheck']!='MATCH':issues.append('PIN_DIFF')
    ok=not issues
    report.update(tier=tier,pinCount=len(want),expectedDNP=sorted(dnp),enetBOM=flags,
        fileCheck='MATCH' if ok else 'REVIEW',nativeBOM='REQUIRES_EDITOR_CHECK',
        decision='PENDING_WEB_EVIDENCE' if ok else 'BLOCKED',release=False)
    return report

def candidate(folder,n,tier,pro,net,out,report):
    # Only accept the previously observed blank/derived attributes and an explicit
    # omitted-connector BOM mismatch. No synthesized library, routing or geometry.
    dnp=set(report['expectedDNP'])
    allowed={'FIELD_DIFF','ATTRIBUTE_DIFF'}|{'BOM_FLAG_'+r for r in dnp}
    check(report['issues'] and set(report['issues'])<=allowed,'OUT_OF_SCOPE')
    data=docs(pro);pcb=pcb_of(data);en=parts(net)
    refs=unique((i,props(pcb,i)['Designator']) for i,_ in items(pcb,'COMPONENT'))
    affected={r for r in dnp if report['enetBOM'][r]=='yes'}
    devs={en[r]['Device'] for r in affected}
    check({r for r,e in en.items() if e['Device'] in devs}==affected,'SHARED_DEVICE')
    page,=[doc for (k,_),doc in data.items() if k=='SCH_PAGE']
    for i,_ in items(page,'COMPONENT'):
        p=props(page,i)
        if p.get('Device') in devs:
            check(p.get('Designator') in affected,'SHARED_SYMBOL')
            check(not any(a.get('parentId')==i and a.get('key')=='Add into BOM' for _,a in items(page,'ATTR')),'INSTANCE_OVERRIDE')
    title='CP82_'+n+'_'+tier+'_REVIEW'
    with zipfile.ZipFile(pro) as z:
        meta=json.loads(z.read('project2.json'))
        src,=[a for a in z.namelist() if a.endswith('.epru')]
        check(src==meta['title']+'.epru','TITLE')
        check(all(a in ['project2.json',src] or a.startswith('IMAGE/') for a in z.namelist()),'EXTRA_DOCUMENT')
        raw=z.read(src).decode().splitlines()
    meta['title']=title
    result=[];changes=[];key=None;deviceEdits=set()
    for line in raw:
        if not line.strip():continue
        head,body=split_record(line);h=json.loads(head);k=h['type'];i=h.get('id')
        if k=='DOCHEAD':
            v=json.loads(body);key=v['docType'],v['uuid']
            v['user']={'uuid':hashlib.sha256((title+'-review').encode()).hexdigest()[:32]}
            v['client']=hashlib.sha256((title+'-local').encode()).hexdigest()[:16]
        elif key[0]=='DEVICE' and key[1] in devs and k=='META':
            v=json.loads(body);a=v['attributes']
            check(a['Add into BOM']=='yes','DEVICE_SOURCE')
            a['Add into BOM']='no';deviceEdits.add(key[1])
        elif key[0]=='PCB' and k=='POURED':
            continue
        elif key[0]=='PCB' and k=='COMPONENT':
            v=json.loads(body);r=refs[i];a=v['attrs']
            check(a.get('Channel ID','') in ('',None,en[r]['Channel ID']),'CHANNEL_CONFLICT')
            if a.get('Channel ID')!=en[r]['Channel ID']:
                a['Channel ID']=en[r]['Channel ID'];changes.append([r,'Channel ID'])
        elif key[0]=='PCB' and k=='ATTR':
            v=json.loads(body);r=refs[v['parentId']]
            if v['key']=='Datasheet':
                check(v['value']=='' and not v['valueVisible'],'DATASHEET_CONTENT')
                changes.append([r,'empty Datasheet']);continue
            if v['key']=='Name' and v['value']!=en[r]['Name']:
                check(not v['valueVisible'] and v['value']==en[r]['Value'],'NAME_CONFLICT')
                v['value']=en[r]['Name'];changes.append([r,'Name'])
        else:
            result.append(line);continue
        result.append(head+'||'+dump(v)+'|')
    check(deviceEdits==devs and len(changes)==len(report['attributeDelta']),'CHANGE_COVERAGE')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,text in [('project2.json',dump(meta)),(title+'.epru','\n'.join(result)+'\n')]:
            z.writestr(zipfile.ZipInfo(name,(2026,12,18,0,0,0)),text.encode(),compress_type=zipfile.ZIP_DEFLATED)
    buf.seek(0);saved=docs(buf);new=pcb_of(saved)
    check(saved.keys()==data.keys(),'DOC_SET')
    for doc,rows in data.items():
        if doc[0]=='PCB':continue
        if doc[0]=='DEVICE' and doc[1] in devs:
            items(rows,'META')[0][1]['attributes']['Add into BOM']='no'
        check(rows==saved[doc],'DOC_DRIFT')
    for k in {t for t,_,_ in pcb+new}-{'POURED','ATTR','COMPONENT'}:
        check(items(pcb,k)==items(new,k),'PCB_DRIFT_'+k)
    check(not items(new,'POURED') and len(items(new,'POUR'))==2,'STALE_FILL')
    check(not delta(new,en),'ATTRIBUTE_READBACK')
    for r,(v,a) in attrs(new).items():
        old,aa=attrs(pcb)[r]
        old['attrs']['Channel ID']=en[r]['Channel ID']
        aa.pop('Datasheet',None);aa['Name']=en[r]['Name']
        check(old==v and aa==a,'ATTRIBUTE_DRIFT')
    target=out/(title+'.epro2')
    with target.open('xb') as f:f.write(buf.getvalue())
    return dict(file=target.name,sha256=sha(target),pcbAttributes=changes,excludeFromBOM=sorted(affected),
                requiresNewImport=True,requiresRepour=True,nativeDRC='NOT_RUN',release=False)

def origin(path,n,tier,raw):
    expected=('CP8_'+n+'_'+tier) if raw else ('CP82_'+n+'_'+tier+'_REVIEW')
    with zipfile.ZipFile(path) as z:
        title=json.loads(z.read('project2.json'))['title']
        check(title==expected or title.startswith(expected+'_'),'UNEXPECTED_PROJECT_TITLE')
        return title

def pair(folder,n,tier,raw):
    before=folder/'before.epro2';after=folder/'after.epro2'
    title=origin(before,n,tier,raw)
    check(origin(after,n,tier,raw)==title,'TITLE_DRIFT')
    x,y=docs(before),docs(after)
    for k in ('PCB','SCH_PAGE'):
        check({u for t,u in x if t==k}=={u for t,u in y if t==k},'DOC_ID_DRIFT_'+k)
    for k in ('PAD_NET','LINE','VIA','POLY','COMPONENT','POUR'):
        check(unique(items(pcb_of(x),k))==unique(items(pcb_of(y),k)),'BEFORE_AFTER_'+k)
    return dict(title=title,before=sha(before),after=sha(after),pcbGeometry='MATCH')

def main():
    a=argparse.ArgumentParser()
    a.add_argument('case');a.add_argument('tier');a.add_argument('folder',type=Path)
    a.add_argument('--ref',type=Path,default=Path('ref'))
    a.add_argument('--candidate',action='store_true')
    args=a.parse_args();f=args.folder
    n,t=args.case,args.tier;ref=args.ref/t/n
    pro=f/'after.epro2';net=f/'after.enet'
    r=dict(case=n,tier=t,release=False,nativeDRC='UNKNOWN',fileCheck='UNKNOWN',decision='BLOCKED')
    try:
        trace=pair(f,n,t,args.candidate)
        r['enetEvidence']=net_profile(net)
        r=inspect(ref,n,t,pro,net)
        r["pair"]=trace
        if args.candidate and r['issues']:
            r['candidate']=candidate(ref,n,t,pro,net,f,r)
    except Exception as exc:
        r.update(decision='BLOCKED',reason=type(exc).__name__+' '+str(exc)[:180])
    print(json.dumps(r,ensure_ascii=False,indent=2))
    return 3 if 'candidate' in r else 0 if r['decision']=='PENDING_WEB_EVIDENCE' else 2
if __name__=='__main__':sys.exit(main())
