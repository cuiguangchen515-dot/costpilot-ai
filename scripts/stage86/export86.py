"""Source-driven native exports using audited per-design JLC templates, KiCad X2 and exact SCH maps."""
from native86 import *
from bridge import dump,split_record
from audit84 import checkcase,parse_cu,gerber
import shutil,base64

def export(proof,f,out,n):
    p=proof/'proof'/n
    checkcase(p,ports=True)
    d=read(p/'routes.json');h=d['board']['height'];count=d['layers']
    net=f/'schematic.enet';sch=parts(net);src=f/'before.epro2';name='CP86_'+n
    check([sha(src),sha(net)]==read(Path(__file__).with_name('templates.json'))[n],'UNREVIEWED_TEMPLATE')
    check(net_profile(net)['profile']=='SCH_FIELDS_PRESENT','SCH_ENET')
    rails=rail_map(p,expected(d['board'])) if n=='LDO2' else {}
    check_symbols(src,net,rails=rails)
    pcb=pcb_of(docs(src));ref=refs(pcb);table=attrs(pcb)
    signals=expected(d['board'])
    check(set(ref.values())==set(sch)==set(d['placement']),'BINDING')
    pins=unique((v['props']['Designator']+'.'+k,q['net']) for v in read(net)['components'].values() for k,q in v['pinInfoMap'].items())
    check(pins==signals,'SOURCE_PINS')
    binding={}
    for r,s in sch.items():
        c,a=table[r]
        check(c['attrs']=={'Unique ID':s['Unique ID']} and 'Channel ID' not in a,'TEMPLATE_FIELDS')
        binding[r]={k:s[k] for k in ('Unique ID','Channel ID','Device','Symbol','Footprint','Name','Supplier','Nominal','Value')}
    # Read the verified copper file for every active layer. Reuse only IDs and non-geometric styling.
    tracks=[];vias=[];padmap={}
    for layer,key in zip(layers(count),['F']+['In'+str(i) for i in range(1,count-1)]+['B']):
        pads,holes,lines=parse_cu(gerber(p/'cam'/('review-'+key+'_Cu.gbr')))
        if key=='F':
            vias=holes;padmap={r:v[0] for r,v in pads.items()}
        tracks.extend((layer,*x) for x in lines)
    check(padmap==signals,'COPPER_NETS')
    check(len(tracks)==len(items(pcb,'LINE')) and len(vias)==len(items(pcb,'VIA')),'SLOT_COUNT')
    nets=sorted(set(signals.values()))
    check(len(nets)==len(items(pcb,'NET')),'NET_COUNT')
    def point(x,y):return round(x/.0254,5),round((y-h)/.0254,5)
    raw=[];private=set();scope=None
    with zipfile.ZipFile(src) as z:
        meta=json.loads(z.read('project2.json'))
        lines=z.read(meta['title']+'.epru').decode().splitlines()
    sourceTitle=items(pcb,'META')[0][1]['title']
    meta['title']=name
    for line in lines:
        if not line.strip():continue
        head,body=split_record(line);a=json.loads(head);t=a['type'];i=a.get('id')
        if not body:raw.append(line);continue
        v=json.loads(body)
        if t=='DOCHEAD':
            scope=v['docType'];private.update([v['client'],*v['user'].values()])
            v['user']={'uuid':hashlib.sha256((name+'-offline').encode()).hexdigest()[:32]}
            v['client']=hashlib.sha256((name+'-local').encode()).hexdigest()[:16]
        elif scope in ('BOARD','SCH','SCH_PAGE','PCB') and t=='META':v['title']=name
        elif scope in ('SYMBOL','SCH_PAGE') and t=='ATTR' and v.get('key')=='File' and v.get('value')==sourceTitle:
            v['value']=name
        elif scope=='DEVICE' and t=='META' and v.get('attributes',{}).get('File','').strip()==sourceTitle:
            v['attributes']['File']=' '+name
        elif scope=='SCH_PAGE' and t=='TEXT' and v['value'].startswith('COSTPILOT'):
            v['value']='COSTPILOT    /    S8.6    /    '+n
        elif scope=='PCB':
            if t=='POURED':continue
            if t=='ATTR' and v['key']=='Datasheet':
                check(not v['valueVisible'] and v['value']=='','DATASHEET');continue
            if t=='COMPONENT':
                r=ref[i];pos=d['placement'][r]
                v['attrs']['Channel ID']=binding[r]['Channel ID']
                v['x'],v['y']=point(pos['x'],pos['y']);v['angle']=pos['angle']%360
            if t=='ATTR' and v['key']=='Designator':v['x'],v['y']=point(*d['labels'][v['value']])
            if t=='PAD_NET':
                _,pid,num,_=json.loads(i)
                v['padNet']=padmap[ref[pid]+'.'+num]
            if t=='NET':a['id']=dump(['NET',nets.pop()])
            if t=='LINE':
                layer,signal,width,(u,w)=tracks.pop()
                v['netName']=signal;v['layerId']=layer;v['width']=width/.0254
                v['startX'],v['startY']=point(*u);v['endX'],v['endY']=point(*w)
            if t=='VIA':
                signal,at,shape=vias.pop()
                v['netName']=signal;v['centerX'],v['centerY']=point(*at)
                v['holeDiameter']=round(.52/.0254,5);v['viaDiameter']=round(shape[1]/.0254,5)
            if t=='POUR':v['netName']=planes(count)[v['layerId']]
        raw.append(dump(a)+'||'+dump(v)+'|')
    check(not tracks and not vias and not nets,'UNUSED')
    body='\n'.join(raw)+'\n'
    check(not any(s in body for s in private if isinstance(s,str) and len(s)>4),'IDENTITY')
    target=out/'projects'/(name+'.epro2')
    with zipfile.ZipFile(target,'x') as z:
        for key,val in [('project2.json',dump(meta)),(name+'.epru',body)]:
            z.writestr(zipfile.ZipInfo(key,(2026,12,18,0,0,0)),val.encode(),compress_type=8)
    built=docs(target)
    result=geometry(built,d,binding,filled=False)
    check(not delta(pcb_of(built),sch),'NATIVE_DELTA')
    check_symbols(target,net,rails=rails)
    check(compare(n,target,net,pin_map=signals)['netCheck']=='MATCH','NATIVE_NETLIST')
    for k in ('RULE','RULE_SELECTOR','LAYER','LAYER_PHYS','POLY'):
        check(items(pcb,k)==items(pcb_of(built),k),'DRIFT_'+k)
    folder=out/'proof'/n;folder.mkdir(parents=True)
    for file in ['routes.json','BOM.csv','schematic.pdf']+(['review.kicad_sch'] if n=='LDO2' else []):
        shutil.copyfile(p/file,folder/file)
    print(n,result,flush=True)
    return dict(sha256=sha(target),counts=result,bindings=binding,sourceSCH=sha(net),template=sha(src),routesSHA=sha(p/'routes.json'))
def build(proof,old,ret,out):
    (out/'projects').mkdir(parents=True,exist_ok=False)
    sources={'LDO2':ret/'LDO_A','NODE4':old/'NODE4','NODE6':old/'NODE6'}
    data={n:export(proof,f,out,n) for n,f in sources.items()}
    prior=sorted({fingerprint(f) for root in (old,ret) for f in root.rglob('schematic.enet')})
    (out/'registry.json').write_text(json.dumps(dict(cases=data,oldProjects=prior,release=False),indent=2))
    for n in NAMES:verify(out,n)
def frontend(out,file):
    data={}
    for n in NAMES:
        verify(out,n)
        f=out/'projects'/('CP86_'+n+'.epro2')
        data[n]=dict(file=f.name,sha256=sha(f),zip=base64.b64encode(f.read_bytes()).decode())
    file.write_text(dump(data))
if __name__=='__main__':
    build(*map(Path,sys.argv[1:5]))
    if len(sys.argv)>5:frontend(Path(sys.argv[4]),Path(sys.argv[5]))
