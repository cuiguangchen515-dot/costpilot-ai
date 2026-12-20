"""Make separate native review projects from audited JLC imports and S7.2 routing."""
from web73 import *
from extract import split_record
from collections import defaultdict
import hashlib
from audit7 import run,contract

def dump(v):return json.dumps(v,separators=(',',':'),ensure_ascii=False)
def mil(x):return round(x/.0254,5)

def assign(records,targets,key,coords):
    """Retain unchanged rows and IDs. Pair remaining rows only within the same net."""
    changes={};pool=defaultdict(list)
    for t in targets:pool[key(t)].append(t)
    missing=[]
    for i,v in records:
        a=pool[key(v)]
        m=next((j for j,t in enumerate(a) if all(abs(t[k]-v[k])<.0001 for k in coords)),None)
        if m is None:missing.append((i,v))
        else:a.pop(m)
    for i,v in missing:
        a=pool[key(v)]
        check(a,'GEOMETRY_SET')
        changes[i]=a.pop(0)
    check(not any(pool.values()),'UNMATCHED_GEOMETRY')
    return changes

def build(tag,folder,base,target):
    src=base/'after.epro2';enet=base/'after.enet'
    info=check73(tag,folder,src,enet)
    check(info['netCheck']=='MATCH' and info['fills']==2,'INPUT_NET_OR_FILL')
    allowed={'ATTRIBUTE_DIFF','FIELD_DIFF'}
    if tag!='RC':allowed.add('VIA_RULE')
    if tag=='TIMER':allowed.update({'VIA_XY_NET','COPPER_LINES','R2_LABEL'})
    if tag=='MCU':allowed.add('R1_LABEL')
    check(all(k in allowed or (tag!='RC' and k.startswith('VIA_SIZE_')) for k in info['issues']),'UNEXPECTED_INPUT')
    if tag=='RC':
        pr=preview(base/'import-changes.csv')
        check(sorted(pr['selected'])==sorted(info['attributeDelta']) and len(pr['selected'])==12,'RC_PREVIEW')
    d=json.loads((folder/'routes.json').read_bytes())
    data=docs(src);pcb=pcb_of(data);en=parts(enet)
    refs=unique((i,props(pcb,i)['Designator']) for i,_ in items(pcb,'COMPONENT'))
    h=d['board']['height']
    def xy(p):return mil(p[0]),mil(p[1]-h)
    vias=[];lines=[]
    for via in d['vias']:
        x,y=xy(via['at']);vias.append(dict(centerX=x,centerY=y,netName=via['net']))
    for t in d['traces']:
        for p,q in zip(t['points'],t['points'][1:]):
            a,b=xy(p);u,v=xy(q)
            lines.append(dict(netName=t['net'],layerId=t['layer']+1,width=mil(t['width']),startX=a,startY=b,endX=u,endY=v))
    vchanges=assign(items(pcb,'VIA'),vias,lambda x:x['netName'],['centerX','centerY'])
    changes=assign(items(pcb,'LINE'),lines,lambda x:x['netName'],['layerId','startX','startY','endX','endY','width'])
    check(tag=='TIMER' or not (vchanges or changes),'UNPLANNED_TRACE_CHANGE')
    with zipfile.ZipFile(src) as z:
        meta=json.loads(z.read('project2.json'))
        raw=z.read(meta['title']+'.epru').decode().splitlines()
    title='CP73_'+tag+'_NATIVE'
    meta['title']=title
    out=[];active=False;labels=[];removed=[];names=[];channels=[]
    for line in raw:
        if not line.strip():continue
        head,body=split_record(line);head=json.loads(head);k=head['type'];i=head.get('id')
        if k=='DOCHEAD':
            v=json.loads(body);active=v['docType']=='PCB'
            # No login names or profile IDs in the review copy.
            v['user']={'uuid':hashlib.sha256((title+'-offline').encode()).hexdigest()[:32]}
            v['client']=hashlib.sha256((title+'-client').encode()).hexdigest()[:16]
            out.append(dump(head)+'||'+dump(v)+'|');continue
        if not active or k not in {'COMPONENT','ATTR','POURED','VIA','LINE'}:
            out.append(line);continue
        if k=='POURED':continue
        v=json.loads(body)
        if k=='COMPONENT':
            r=refs[i];a=v['attrs'];check(a.get('Channel ID','') in ('',en[r]['Channel ID']),'CHANNEL_CONFLICT')
            a['Channel ID']=en[r]['Channel ID'];channels.append(r)
        elif k=='ATTR':
            r=refs[v['parentId']]
            if v['key']=='Datasheet':
                check(v['value']=='' and not v['valueVisible'],'NONEMPTY_DATASHEET')
                removed.append(r);continue
            if v['key']=='Name':
                check(not v['valueVisible'] and v['value']==en[r]['Value'],'NAME_SOURCE')
                v['value']=en[r]['Name'];names.append(r)
            if v['key']=='Designator':
                x,y=xy(d['labels'][r])
                if abs(v['x']-x)>.0001 or abs(v['y']-y)>.0001:
                    labels.append(r);v.update(x=x,y=y)
        elif k=='VIA':
            v.update(vchanges.get(i,{}));v.update(holeDiameter=mil(d['hole']),viaDiameter=mil(d['viaSize']))
        elif k=='LINE':v.update(changes.get(i,{}))
        out.append(dump(head)+'||'+dump(v)+'|')
    check(sorted(names)==sorted(channels)==sorted(removed)==sorted(en),'PROPERTY_COVERAGE')
    check(sorted(labels)=={'TIMER':['R2'],'MCU':['R1']}.get(tag,[]),'LABEL_DRIFT')
    tmp=target.with_suffix('.partial')
    check(not tmp.exists() and not target.exists(),'OUTPUT_EXISTS')
    try:
        with zipfile.ZipFile(tmp,'x') as z:
            for name,value in [('project2.json',dump(meta)),(title+'.epru','\n'.join(out)+'\n')]:
                entry=zipfile.ZipInfo(name,(2026,12,17,0,0,0))
                z.writestr(entry,value.encode(),compress_type=zipfile.ZIP_DEFLATED)
        saved=docs(tmp);new=pcb_of(saved)
        check(data.keys()==saved.keys() and all(saved[k]==data[k] for k in data if k[0]!='PCB'),'DOCUMENT_DRIFT')
        for k in {r[0] for r in pcb+new}-{'ATTR','COMPONENT','VIA','LINE','POURED'}:
            check(items(pcb,k)==items(new,k),'PCB_DRIFT '+k)
        check(not items(new,'POURED') and len(items(new,'POUR'))==2,'STALE_FILL')
        report=check73(tag,folder,tmp,enet)
        check(report['netCheck']=='MATCH' and not report['attributeDelta'] and not report['observations'],'AFTER_DIFF')
        check(sorted(report['issues'])==['GND_POURS','NO_FRESH_FILL_RECORDS'],'UNEXPECTED_READBACK '+str(report['issues']))
        check(not target.exists(),'OUTPUT_EXISTS')
        tmp.rename(target)
    except Exception:
        if tmp.exists() and not target.exists():tmp.unlink()
        raise
    return dict(sample=tag,file=target.name,sha256=sha(target),source=sha(src),netlist=sha(enet),
        checkedPreview=(tag=='RC'),sourcePropertyDiff=info['attributeDelta'],remainingComparedProperties=report['attributeDelta'],
        pins=len(pins(tag)),parts=len(names),viaCount=len(vias),traceCount=len(lines),movedVias=len(vchanges),
        adjustedLines=len(changes),movedLabels=labels,viaRuleFailures=report['viaRuleFailures'],padNets=report['netCheck'],
        fills=0,requiresNativeRepour=True,nativeDRC='NOT_RUN',decision='PENDING_WEB_TEST',release=False)

def main(reference,old,new,out):
    run(reference)
    out.mkdir(parents=True,exist_ok=False)
    rows=[build(n,reference/n,(new if n=='RC' else old)/n,out/('CP73_'+n+'_NATIVE.epro2')) for n in contract]
    print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
