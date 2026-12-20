"""Compose four single-sheet native projects from reviewed part definitions and independent routed designs."""
from check87 import *
from bridge import dump,split_record
from audit84 import checkcase
import copy,shutil,base64
def attrlist(rows,owner):
    return [v for i,v in items(rows,'ATTR') if v['parentId']==owner]
def fresh(rows,k):
    return copy.deepcopy(items(rows,k)[0][1])
def keyFor(name):
    # These are private document IDs, never supplier or component catalogue numbers.
    return hashlib.sha256(('costpilot:local:s87:'+name).encode()).hexdigest()[:16]
def draw(out,k,i,q):
    q=copy.deepcopy(q)
    if i.startswith('ie') and 'zIndex' in q:q['zIndex']=int(i[2:])
    out.append((k,i,q))
def profile(d,base,src,slot):
    n=d['board']['name'];parts=d['board']['parts']
    s=page(base);schref=refs(s);bindings={};library={};donor={};local={}
    components=[(i,q) for i,q in items(s,'COMPONENT') if schref[i]]
    check(len(components)>=len(parts),'SHEET_SPACE')
    for part,(i,_) in zip(parts,components):
        r=part['ref'];old={'BUS':'J5','ADC':'J3'}[n] if r=='J1' else r
        a=src[old];owner=schref[i];e=src[owner]
        check(a['Value']==part['mpn'] and a['Nominal']==part['value'],'CATALOG '+r)
        sym=copy.deepcopy(base['SYMBOL',a['Symbol']]);dev=copy.deepcopy(base['DEVICE',a['Device']])
        uid=keyFor(n+'-SYMBOL-'+r);did=keyFor(n+'-DEVICE-'+r)
        name='Stage7_'+n+'_'+r
        # Retain the observed sheet slot's unique/channel pair, including the document order.
        # The fresh schematic export must independently confirm both after import.
        binding=dict(a,Device=did,Symbol=uid,Name=name)
        for field in ('Unique ID','Channel ID'):binding[field]=e[field]
        check(slot[owner]['Channel ID']==binding['Channel ID'] and slot[owner]['Unique ID']==binding['Unique ID'],'SLOT_MISMATCH')
        bindings[r]=binding;donor[r]=old;local[r]=owner
        for rows in (dev,sym):items(rows,'META')[0][1]['title']=name
        fields=items(dev,'META')[0][1]['attributes'];fields.update(Name=name,Symbol=uid)
        for _,q in items(sym,'ATTR'):
            if q['key']=='Name':q['value']=name
        if r=='J1':
            # Incoming header faces right. The verified 4/7-position donors face left.
            for k,pin in items(sym,'PIN'):
                check(pin['rotation']==0 and pin['x']==-60,'HEADER_AXIS')
                pin.update(x=60,rotation=180)
                num=children(sym,k)['Pin Number']
                spec=next(q for q in part['pads'] if q['id']==num)
                for q in attrlist(sym,k):
                    if q['key']=='Pin Type':q['value']=ROLES[spec.get('role','passive')]
                    if q['x'] is not None:q['x']=-q['x']
                    if q['key']=='Pin Name':q['align']='RIGHT_MIDDLE'
        library['SYMBOL',uid]=sym;library['DEVICE',did]=dev
        fp=a['Footprint'];library['FOOTPRINT',fp]=base['FOOTPRINT',fp]
    return bindings,library,donor,local

def schematic(d,base,bindings,lib,donor,slots,title):
    b=d['board'];s=page(base);table=unique((r,(i,q)) for i,q in items(s,'COMPONENT') for r in [refs(s)[i]])
    frame=children(s,'ie0')
    for k in ('SYMBOL','DEVICE'):
        key=k,frame[k.title()];lib[key]=copy.deepcopy(base[key])
        if k=='DEVICE':items(lib[key],'META')[0][1]['attributes']['File']=' '+title
        else:
            for _,q in items(lib[key],'ATTR'):
                if q['key']=='File':q['value']=title
    rows=[]
    for k,i,q in s:
        if k=='CANVAS' or i=='ie0' or k=='ATTR' and q['parentId']=='ie0':
            draw(rows,k,i,dict(q,value=title) if q.get('key')=='File' else q)
    captions=[(19.05,'COSTPILOT    /    S8.7    /    '+b['name']+str(d['layers'])),(26.67,'ENGINEERING REVIEW     |     NOMINAL ONLY')]
    captions+=([(31,'01     I2C   /   temperature, memory and digital expansion')] if b['name']=='BUS' else
               [(115,'01     SPI   /   10-bit converter and reference'),(216,'02     Analog inputs   /   1k and 10n low-pass filters')])
    for j,(y,label) in enumerate(captions):
        text=items(s,'TEXT')[min(j,2)][1]
        draw(rows,'TEXT','ie'+str(19+j),dict(text,value=label,x=80,y=round(y/.254,5)))
    wires=[]
    for part in b['parts']:
        r=part['ref'];a=bindings[r];parent,old=table[donor[r]];i,slot=table[slots[r]]
        x,y=[round(mm/1.27)*5 for mm in b['sheet'][r]]
        draw(rows,'COMPONENT',i,dict(slot,x=x,y=y,attrs={'Unique ID':a['Unique ID']}))
        for j,value in enumerate(attrlist(s,parent),1):
            q=dict(value,parentId=i);k=q['key']
            if k=='Designator':q['value']=r
            elif k!='Footprint':q['value']=a[k]
            if q['x'] is not None:q.update(x=round(x+q['x']-old['x'],5),y=round(y+q['y']-old['y'],5))
            draw(rows,'ATTR','ie'+str(int(i[2:])+j),q)
        pinmap=pins(lib['SYMBOL',a['Symbol']])
        for q in part['pads']:
            pin,_=pinmap[q['id']];u=x+pin['x'];v=y+pin['y']
            right=pin['rotation']==180
            wires.append((u,v,u+(25 if right else -25),q['net']))
    label=next(v for _,v in items(s,'ATTR') if v['key']=='NET')
    for j,(u,v,w,net) in enumerate(wires):
        i='ie'+str(445+2*j)
        draw(rows,'WIRE',i,fresh(s,'WIRE'))
        draw(rows,'LINE','line'+str(j),dict(fresh(s,'LINE'),lineGroup=i,startX=u,startY=v,endX=w,endY=v))
        draw(rows,'ATTR','ie'+str(446+2*j),dict(label,parentId=i,value=net,x=w,y=v,align='LEFT_BOTTOM' if w>u else 'RIGHT_BOTTOM'))
    draw(rows,'META','META',dict(fresh(s,'META'),title=title))
    return rows

def board(d,base,bindings,lib,donor,title):
    src=pcb_of(base);b=d['board'];h=b['height'];w=b['width']
    out=[];ref=refs(src);lookup=unique((ref[i],(i,c)) for i,c in items(src,'COMPONENT'))
    for k,i,q in src:
        if k not in ('COMPONENT','ATTR','LINE','VIA','POLY','POUR','POURED','RULE_SELECTOR','PAD_NET','NET','META'):draw(out,k,i,q)
    def xy(x,y):return (round(x/.0254,5),round((y-h)/.0254,5))
    def rectangle(g):
        a,c=xy(g,h-g);e,f=xy(w-g,g)
        return [a,c,'L',e,c,e,f,a,f,a,c]
    m=0
    def place(k,q):
        nonlocal m
        i='ie'+str(m);m+=1;draw(out,k,i,q);return i
    for part in b['parts']:
        r=part['ref'];a=bindings[r];pos=d['placement'][r];parent,temp=lookup[donor[r]]
        x,y=xy(pos['x'],pos['y'])
        key=place('COMPONENT',dict(temp,x=x,y=y,angle=pos['angle']%360,attrs={k:a[k] for k in ('Unique ID','Channel ID')}))
        for value in attrlist(src,parent):
            q=dict(value,parentId=key);k=q['key']
            if k=='Designator':
                lx,ly=xy(*d['labels'][r]);q.update(x=lx,y=ly,value=r)
            elif k!='Description':q['value']=a[k]
            place('ATTR',q)
        lut=unique((q['num'],pid) for pid,q in items(lib['FOOTPRINT',a['Footprint']],'PAD'))
        for pad in part['pads']:
            j=pad['id']
            draw(out,'PAD_NET',dump(['PAD_NET',key,j,lut[j]]),dict(fresh(src,'PAD_NET'),padNet=pad['net']))
    for t in d['traces']:
        for aa,bb in zip(t['points'],t['points'][1:]):
            x,y=xy(*aa);u,v=xy(*bb)
            place('LINE',dict(fresh(src,'LINE'),startX=x,startY=y,endX=u,endY=v,layerId=[1,2,16][t['layer']],netName=t['net'],width=t['width']/.0254))
    for q in d['vias']:
        x,y=xy(*q['at']);place('VIA',dict(fresh(src,'VIA'),centerX=x,centerY=y,netName=q['net']))
    for i,q in items(src,'POUR'):
        key=place('POUR',dict(q,path=[rectangle(.5)]))
        sel=next(v for id_,v in items(src,'RULE_SELECTOR') if json.loads(id_)[1]==['POUR',i])
        draw(out,'RULE_SELECTOR',dump(['RULE_SELECTOR',['POUR',key]]),sel)
    place('POLY',dict(fresh(src,'POLY'),path=rectangle(0)))
    for net in sorted(set(expected(b).values())):draw(out,'NET',dump(['NET',net]),fresh(src,'NET'))
    draw(out,'META','META',dict(fresh(src,'META'),title=title))
    return out
def encode(template,lib,target):
    title=target.stem
    with zipfile.ZipFile(template) as z:
        meta=json.loads(z.read('project2.json'));rows=z.read(template.stem+'.epru').decode().splitlines()
    meta['title']=title;headers={}
    for line in rows:
        h,b=split_record(line)
        if json.loads(h)['type']=='DOCHEAD':
            q=json.loads(b);headers[q['docType']]=q
    buf=[]
    for (kind,uid),rows in lib.items():
        head=dict(headers[kind],uuid=uid,client=keyFor(title+'-client'),user={'uuid':keyFor(title+'-local')+keyFor(title+'-owner')})
        buf.append(dump(dict(type='DOCHEAD'))+'||'+dump(head)+'|')
        check(len(set((k,i) for k,i,q in rows))==len(rows),'DUPLICATE '+kind)
        for num,(k,i,v) in enumerate(rows,1):
            buf.append(dump(dict(type=k,ticket=num,id=i))+'||'+dump(v)+'|')
    with zipfile.ZipFile(target,'x') as z:
        for label,data in [('project2.json',dump(meta)),(title+'.epru','\n'.join(buf)+'\n')]:
            z.writestr(zipfile.ZipInfo(label,(2026,12,18,0,0,0)),data.encode(),compress_type=8)
    check(docs(target)==lib,'NATIVE_SERIALIZATION')

def build(ref,old,ret,out):
    report=review86(old,ret)
    registry=read(old/'registry.json');(out/'projects').mkdir(parents=True,exist_ok=False)
    catalog={}
    for n in CASES:
        p=ref/'proof'/n
        original=checkcase(p);d=read(p/'routes.json');title='CP87_'+n
        donorName='NODE'+n[-1];slotName='NODE'+('6' if n[-1]=='4' else '4')
        verify(old,donorName)
        template=old/'projects'/('CP86_'+donorName+'.epro2');base=docs(template)
        bindings,lib,donor,slots=profile(d,base,registry['cases'][donorName]['bindings'],registry['cases'][slotName]['bindings'])
        sc=schematic(d,base,bindings,lib,donor,slots,title)
        pc=board(d,base,bindings,lib,donor,title)
        for (k,i),rows in base.items():
            if k in ('BOARD','SCH'):lib[k,i]=[('META','META',dict(fresh(rows,'META'),title=title))]
            if k=='PCB':lib[k,i]=pc
            if k=='SCH_PAGE':lib[k,i]=sc
            if k=='CONFIG':lib[k,i]=rows
        path=out/'projects'/(title+'.epro2')
        encode(template,lib,path)
        data=docs(path)
        counts=geometry(data,d,bindings,filled=False)
        check(all(counts[k]==original[k] for k in ('pins','parts','nets','vias','segments','layers')),'KICAD_DIFF')
        pinCheck=sheet(data,d,bindings)
        folder=out/'proof'/n;folder.mkdir(parents=True)
        for f in ('routes.json','BOM.csv','schematic.pdf'):shutil.copyfile(p/f,folder/f)
        catalog[n]=dict(sha256=sha(path),routesSHA=sha(p/'routes.json'),counts=counts,bindings=bindings,
                        reusedSheetPositions=slots,donors=donor,sourceBoard=donorName,channelCheck='PENDING_FRESH_SCH_ENET')
        print(n,counts,pinCheck,flush=True)
    prior=sorted(set(registry['oldProjects'])|{fingerprint(ret/n/'schematic.enet') for n in NAMES})
    (out/'registry.json').write_text(json.dumps(dict(cases=catalog,oldProjects=prior,release=False),indent=2))
    for n in CASES:verify87(out,n)

def frontend(old,base,target):
    data={}
    for n in (*NAMES,*CASES):
        if n in NAMES:
            verify(old,n);file=old/'projects'/('CP86_'+n+'.epro2')
        else:
            verify87(base,n);file=base/'projects'/('CP87_'+n+'.epro2')
        data[n]=dict(file=file.name,sha256=sha(file),zip=base64.b64encode(file.read_bytes()).decode(),operatorReviewed=n in NAMES)
    target.write_text(dump(data))
if __name__=='__main__':
    build(*map(Path,sys.argv[1:5]))
    if len(sys.argv)>5:frontend(Path(sys.argv[2]),Path(sys.argv[4]),Path(sys.argv[5]))
