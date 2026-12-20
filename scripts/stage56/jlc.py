"""Build separately named two-layer import candidates. No live editor APIs."""
import sys,json,zipfile,hashlib,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage4'))
from extract import docs,props,items,unique,split_record
from verify import read,sha,check,verify

def dump(x):return json.dumps(x,separators=(',',':'),ensure_ascii=False)
def uid(x):return hashlib.sha256(x.encode()).hexdigest()[:16]
def mil(x):return round(x/.0254,5)
def boarddoc(d):return next(v for (k,_),v in d.items() if k=='PCB')
def project(p):
    with zipfile.ZipFile(p) as z:
        meta=json.loads(z.read('project2.json'))
        raw=z.read(meta['title']+'.epru').decode()
    pre=[];board=[];post=[];dst=pre
    for line in raw.splitlines():
        if line.startswith('{"type":"DOCHEAD"'):
            if json.loads(split_record(line)[1])['docType']=='PCB':dst=board
            elif dst is board:dst=post
        dst.append(line)
    check(board and post,'PCB section')
    return meta,pre,board,post

def make(folder,source,template,target):
    d=read(folder/'routes.json');b=d['board'];tag=d['name']
    check(d['layers']==2 and sha(source)==b['hashes'][0],'TWO_LAYER_INPUT')
    meta,pre,old,post=project(source)
    data=docs(source);pcb=boarddoc(data)
    raw=old if tag!='555' else project(template)[2]
    templatepcb=boarddoc(docs(template))
    head,content=split_record(old[0])
    rows=[];out=[]
    # Preserve board metadata and layer rules. Drop all old copper and fill caches.
    for s in raw[1:]:
        if not s:continue
        h,v=split_record(s);k=json.loads(h)['type']
        if k=='META':rows.append(next(r for r in old if r.startswith('{"type":"META"')))
        elif k=='NET' and v:continue
        elif k not in ('COMPONENT','ATTR','PAD_NET','LINE','VIA','POLY','POUR','POURED','TEARDROP'):rows.append(s)
    ticket=max(json.loads(s.split('||')[0])['ticket'] for s in rows)
    def add(k,i,v):
        nonlocal ticket
        ticket+=1;out.append(dump(dict(type=k,ticket=ticket,id=i))+'||'+dump(v)+'|')
    def sample(t):return copy.deepcopy(items(templatepcb,t)[0][1])
    for net in sorted(set(p['net'] for p in d['pads'].values())):add('NET',dump(['NET',net]),sample('NET'))
    sch=next(r for (k,_),r in data.items() if k=='SCH_PAGE')
    parts={p['Designator']:p for i,c in items(sch,'COMPONENT') if (p:=props(sch,i)).get('Designator')}
    refs={props(pcb,i)['Designator']:(i,v) for i,v in items(pcb,'COMPONENT')}
    y0=-250-mil(b['height'])
    def xy(x,y):return mil(x),round(y0+mil(y),5)
    for ref,t in d['placement'].items():
        a=parts[ref];dev=a['Device'];lib=items(data['DEVICE',dev],'META')[0][1];fp=lib['attributes']['Footprint']
        footprint=data['FOOTPRINT',fp]
        if ref in refs:
            i,c=refs[ref];c=copy.deepcopy(c)
        else:
            i=uid(tag+ref);c=sample('COMPONENT')
            c['attrs'].update({'DeviceName':dump(dict(name=lib['title'],source='',uuid=dev)),'Unique ID':a['Unique ID'],'Channel ID':'$1I'+str(int(a['Unique ID'][3:])+1)})
        c['x'],c['y']=xy(t['x'],t['y']);c['angle']=t['angle']
        c['pinSwapInfo']={i+j:dict(pinClass='',differentialPairClass='') for j,p in items(footprint,'PAD')}
        add('COMPONENT',i,c)
        for j,pad in items(footprint,'PAD'):
            n=pad['num'];v=sample('PAD_NET');v['padNet']=d['pads'][ref+'.'+n]['net']
            add('PAD_NET',dump(['PAD_NET',i,n,j]),v)
        keys={v['key']:j for j,v in items(footprint,'ATTR')}
        for key,value in [('Footprint',fp),('Device',dev),('Designator',ref)]:
            v=copy.deepcopy(next(v for j,v in items(templatepcb,'ATTR') if v['key']==key))
            v.update(parentId=i,value=value)
            if key=='Designator':
                u,z=d['labels'][ref];v.update(fontSize=30,strokeWidth=5,angle=0)
                v['x'],v['y']=xy(u-.32*len(ref),z-.38)
            add('ATTR',i+keys.get(key,'e0'),v)
    def outline(delta):
        w,h=mil(b['width'])-delta,mil(b['height'])-delta
        return [delta,y0+h,'L',w,y0+h,w,y0+delta,delta,y0+delta,delta,y0+h]
    v=sample('POLY');v['path']=outline(0);add('POLY',uid(tag+'edge'),v)
    for i,t in enumerate(d['traces']):
        for j,(a,c) in enumerate(zip(t['points'],t['points'][1:])):
            v=sample('LINE');v.update(layerId=t['layer']+1,width=mil(t['width']),netName=t['net'])
            v['startX'],v['startY']=xy(*a);v['endX'],v['endY']=xy(*c)
            add('LINE',uid(f'{tag}-line-{i}-{j}'),v)
    for j,via in enumerate(d['vias']):
        v=sample('VIA');v['centerX'],v['centerY']=xy(*via['at'])
        v.update(holeDiameter=mil(d['hole']),viaDiameter=mil(d['viaSize']),netName=via['net'])
        add('VIA',uid(f'{tag}-via-{j}'),v)
    for i,v in items(templatepcb,'POUR'):
        add('POUR',uid(tag+i),dict(v,path=[outline(mil(.5))]))
    title='CP_S456_'+tag+('_REVIEW' if tag=='555' else '_R1')
    meta['title']=title
    lines=pre+[dump(dict(json.loads(head),ticket=ticket))+'||'+content+'|']+rows+out+post
    with zipfile.ZipFile(target,'x',8) as z:
        z.writestr('project2.json',dump(meta))
        z.writestr(title+'.epru','\n'.join(lines)+'\n')
    reread=docs(target);dest=boarddoc(reread)
    check(reread.keys()==data.keys() and all(reread[k]==data[k] for k in data if k[0]!='PCB'),'DOCUMENT_DRIFT')
    ids=unique((i,props(dest,i)) for i,v in items(dest,'COMPONENT'))
    actual=unique((ids[k[1]]['Designator']+'.'+k[2],v['padNet']) for i,v in items(dest,'PAD_NET') for k in [json.loads(i)])
    check(actual=={k:p['net'] for k,p in d['pads'].items()},'PIN_DIFF')
    for i,c in items(dest,'COMPONENT'):
        a=ids[i];ref=a['Designator'];t=d['placement'][ref]
        check(a['Device']==parts[ref]['Device'] and a['Footprint']==items(data['DEVICE',a['Device']],'META')[0][1]['attributes']['Footprint'],'BINDING')
        check((c['x'],c['y'])==xy(t['x'],t['y']) and c['angle']==t['angle'],'POSE')
    check(len(items(dest,'POUR'))==2 and not items(dest,'POURED') and not items(dest,'TEARDROP'),'FILL_CACHE')
    lines=[(v['netName'],v['layerId'],v['width'],v['startX'],v['startY'],v['endX'],v['endY']) for _,v in items(dest,'LINE')]
    check(lines==[(t['net'],t['layer']+1,mil(t['width']),*xy(*p),*xy(*q)) for t in d['traces'] for p,q in zip(t['points'],t['points'][1:])],'TRACE')
    check([(v['netName'],v['centerX'],v['centerY']) for _,v in items(dest,'VIA')]==[(v['net'],*xy(*v['at'])) for v in d['vias']],'VIA')
    return dict(file=target.name,sha256=sha(target),input=sha(source),refs=len(ids),pins=len(actual),tracks=len(lines),vias=len(d['vias']),
                savedFileReadback='MATCH',nativeImport='PENDING',nativeDrc='NOT_RUN',rebuildPours=True)
if __name__=='__main__':
    root,target=map(Path,sys.argv[1:3]);verify(root);target.mkdir(exist_ok=False)
    src=[Path(v)/'after.epro2' for v in sys.argv[3:]]
    check(len(src)==3,'3V3 1V8 555')
    reports=[make(root/n,p,src[0],target/('CP_S456_'+n+('_REVIEW' if n=='555' else '_R1')+'.epro2')) for n,p in zip(['3V3','1V8','555'],src)]
    (target/'readback.json').write_text(json.dumps(reports,indent=2))
