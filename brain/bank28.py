"""Compose 2–4 passive lanes from verified part primitives. No complete board lookup."""
import base64
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import core_tools as c
import quality
import rc_sheet
import sheet18
import native25
from core_tools import check, items
from engineering import one

BASE=c.ROOT/'refs99/CP99_C5_RC.epro2'
BASE_SHA='6f2be707b1e1681534c6481fd70e0e92cdae8f9f40e2f2c90273929aa2ada4d0'
M=.0254
WIDTH=34
def mil(x):
    return round(x/M,7)


def digest(key):
    return hashlib.sha256(('CostPilot/S28/'+key).encode()).hexdigest()[:16]


def frequency(depth,nf):
    # Unbuffered equal R,C ladder. H2(s)=1/(1+3sRC+(sRC)^2), unloaded.
    scale=1 if depth==1 else math.sqrt(2/(7+math.sqrt(53)))
    return round(scale/(2*math.pi*10000*nf*1e-9),3)


def validate(spec):
    check(type(spec)==list and 2<=len(spec)<=4,'CHANNELS')
    for a in spec:
        check(type(a)==list and len(a)==2 and all(type(v)==int for v in a)
              and a[0] in (1,2) and a[1] in (10,15),'STAGE')
    return spec


def netlist(spec):
    """Independent electrical contract: each stage is one series R and one shunt C."""
    out={}
    for i,(n,nf) in enumerate(validate(spec),1):
        a,b='IN'+str(i),'OUT'+str(i)
        out['J'+str(2*i-1)]=(a,'GND')
        for j in range(1,n+1):
            end=b if j==n else 'MID'+str(i)
            out[f'R{i}{j}']=(a,end)
            out[f'C{i}{j}']=(end,'GND')
            a=end
        out['J'+str(2*i)]=(b,'GND')
    return out


def pins(spec):
    return {ref+'.'+str(i):net for ref,pair in netlist(spec).items() for i,net in enumerate(pair,1)}


def reflow_a4(page,spec):
    """Map original pin and wire anchors together. Leave PCB primitives and IDs alone."""
    anchors={}
    for i,(depth,nf) in enumerate(spec):
        sy=197+i*min(316,620//(len(spec)-1))
        y={2:180,3:150,4:120}[len(spec)]+i*{2:270,3:190,4:140}[len(spec)]
        xs={105:70,235:140,295:200,365:240,1325:930,1390:970,1450:1030}
        for j in range(depth):
            x=525+j*400 if depth==2 else 650
            u=350+j*330 if depth==2 else 470
            xs.update({x:u,x-30:u-30,x+30:u+30,x+188:u+140})
        for x,u in xs.items():
            for dy,dv in [(0,0),(10,10),(20,20),(33,20),(63,50),(93,80),(133,100)]:
                anchors[x,sy+dy]=(u,y+dv)
        anchors[125,sy-44]=(260,y+70)
    offsets={}
    centers={}
    for kind,uid,v in page:
        if kind=='COMPONENT' and uid!='ie0':
            x,y=v['x'],v['y']
            u,w=anchors[x,y]
            offsets[uid]=(u-x,w-y)
            v.update(x=u,y=w)
        elif kind=='LINE':
            for prefix in ('start','end'):
                xx,yy=prefix+'X',prefix+'Y'
                v[xx],v[yy]=anchors[v[xx],v[yy]]
            if v['startY']==v['endY']:
                seg=(abs(v['startX']-v['endX']),(v['startX']+v['endX'])//2,v['startY']-15)
                key=v['lineGroup']
                centers[key]=max(seg,centers.get(key,seg))
        elif kind=='TEXT':
            if v['value'].startswith('CH'):
                u,w=anchors[v['x'],v['y']]
                i=int(v['value'][2])
                n,nf=spec[i-1]
                v.update(x=u,y=w,fontSize=11,value=f'CH{i}   /   {n} STG   /   {frequency(n,nf):.3f} Hz')
            elif v['x']==90:v.update(x=75,y=73,fontSize=16)
            else:v.update(x=610,y=73,fontSize=10)
    for _,a in items(page,'ATTR'):
        parent=a['parentId']
        if parent in offsets and a['x'] is not None:
            dx,dy=offsets[parent]
            a.update(x=a['x']+dx,y=a['y']+dy)
        if a['key']=='NET':
            _,x,y=centers[parent]
            if a['value']=='GND':x,y=885,{2:180,3:150,4:120}[len(spec)]+85
            a.update(x=x,y=y)


def native_frame(doc,validate=True):
    page=c.page(doc)
    sym=doc['SYMBOL',c.children(page,'ie0')['Symbol']]
    rects=[[v['dotX1'],v['dotY1'],v['dotX2']-v['dotX1'],v['dotY2']-v['dotY1']]
           for _,v in items(sym,'RECT')]
    title,outer,inner=sorted(rects,key=lambda a:a[2])
    if validate:
        def inside(x,y):
            check(inner[0]+5<=x<=inner[0]+inner[2]-5 and inner[1]+5<=y<=inner[1]+inner[3]-5
                  and (x<title[0]-5 or y<title[1]-5),'FRAME_OR_TITLE')
        def grid(x,y):
            check(x%10==y%10==0,'OFF_GRID')
        for uid,v in items(page,'COMPONENT'):
            if uid=='ie0':continue
            grid(v['x'],v['y'])
            for _,pin in items(doc['SYMBOL',c.children(page,uid)['Symbol']],'PIN'):
                grid(v['x']+pin['x'],v['y']+pin['y'])
        for _,v in items(page,'LINE'):
            grid(v['startX'],v['startY'])
            grid(v['endX'],v['endY'])
        for _,points in sheet18.view(doc)['paths']:
            for pt in points.split():inside(*map(float,pt.split(',')))
        for t,_,v in page:
            if t=='TEXT' or (t=='ATTR' and v['parentId']!='ie0' and v['valueVisible'] and v['value']):
                x,y,u,w=quality.sheet_box(v)
                inside(x,y)
                inside(u,w)
    return dict(rects=rects,legacy=not validate)


def compose(spec,title,legacy=False):
    nets=netlist(spec)
    check(c.bridge.sha(BASE)==BASE_SHA,'SOURCE')
    source=c.docs(BASE)
    doc=deepcopy(source)
    page=c.page(doc)
    pcb=c.bridge.pcb_of(doc)
    old_s=c.page(source)
    old_p=c.bridge.pcb_of(source)
    src={ref:pid for pid,_ in items(old_s,'COMPONENT') if (ref:=c.children(old_s,pid).get('Designator'))}
    bsrc={c.children(old_p,pid)['Designator']:pid for pid,_ in items(old_p,'COMPONENT')}
    page[:]=[(t,i,v) for t,i,v in page if t in ('CANVAS','META') or
             (t=='COMPONENT' and i=='ie0') or (t=='ATTR' and v['parentId']=='ie0')]
    pcb[:]=[(t,i,v) for t,i,v in pcb if t not in ('COMPONENT','ATTR','PAD_NET','LINE','NET','VIA','POUR','POLY')]
    for (kind,_),records in doc.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            one(v for _,v in items(records,'META'))['title']=title
    sheet,sym,dev=rc_sheet.frame(doc)
    for field,val in [('Title',f'RC bank / {len(spec)} channels'),('Rev','S30'),('File',title)]:
        sheet[field]['value']=sym[field]['value']=val
        dev[field]=' '+val

    height=10*len(spec)+2
    def add(g,t,v):
        idx=100+len(g)
        if 'zIndex' in v:
            v['zIndex']=idx
        g.append((t,'ie'+str(idx),v))
        return g[-1][1]

    def text(x,y,val,size):
        add(page,'TEXT',dict(items(old_s,'TEXT')[0][1],x=x,y=y,value=val,fontSize=size))

    text(90,90,'COSTPILOT    /    RC FILTER BANK    /    S30',18)
    text(910,90,f'{WIDTH} x {height} mm    /    2 LAYERS    /    COMMON GND    /    UNLOADED',11)
    seq=1
    def part(ref,kind,sx,sy,px,py,nf):
        nonlocal seq
        seq+=1
        ss,bb=src[kind],bsrc[kind]
        orig=c.children(old_s,ss)
        device=deepcopy(source['DEVICE',orig['Device']])
        symbol=deepcopy(source['SYMBOL',orig['Symbol']])
        did,sid,uid=[digest(s+ref+('/10' if kind=='C1' and nf==10 else '')) for s in ['dev','sym','uid']]
        name='CP30_'+ref+('_10n' if kind=='C1' and nf==10 else '')
        meta=one(v for _,v in items(device,'META'))
        meta['title']=name
        attr=meta['attributes']
        attr.update(Symbol=sid,Name=name)
        if kind=='C1' and nf==10:
            attr.update(Nominal='10n',Value='0603B103K500NT',Supplier='C57112')
        one(v for _,v in items(symbol,'META'))['title']=name
        for _,v in items(symbol,'ATTR'):
            if v['key'] in ('Value','Name'):
                v['value']=attr[v['key']]
        doc['SYMBOL',sid]=symbol
        doc['DEVICE',did]=device
        fields=dict(attr,Device=did,Designator=ref)
        fields['Unique ID']=uid
        inst=deepcopy(dict(items(old_s,'COMPONENT'))[ss])
        inst.update(x=sx,y=sy,attrs={'Unique ID':uid})
        pid=add(page,'COMPONENT',inst)
        for _,t in items(old_s,'ATTR'):
            if t['parentId']!=ss:continue
            a=dict(t,parentId=pid)
            key=a['key']
            if key!='Footprint':
                a['value']=fields[key]
            if a['x'] is not None:
                a.update(x=sx,y=sy)
                if key in ('Designator','Nominal'):
                    x,y=rc_sheet.TEXT[kind][int(key=='Nominal')]
                    ox,oy=rc_sheet.POSE[kind]
                    a.update(x=sx+x-ox,y=sy+y-oy)
            add(page,'ATTR',a)
        pc=deepcopy(dict(items(old_p,'COMPONENT'))[bb])
        pc.update(x=mil(px),y=mil(-py),attrs={'Unique ID':uid,'Channel ID':'$1ie'+str(seq)})
        pp=add(pcb,'COMPONENT',pc)
        for _,t in items(old_p,'ATTR'):
            if t['parentId']!=bb:continue
            a=dict(t,parentId=pp,value=fields[t['key']])
            if t['key'] not in ('Device','Footprint'):
                a.update(x=pc['x'],y=pc['y'])
            if t['key']=='Designator':
                a.update(y=mil(-py+(3.55 if kind[0]=='J' else 2.55 if kind=='C1' else 1.775)),
                         fontSize=mil(.9))
            add(pcb,'ATTR',a)
        for key,v in items(old_p,'PAD_NET'):
            tag,owner,num,pad=json.loads(key)
            if owner==bb:
                k=json.dumps([tag,pp,num,pad],separators=(',',':'))
                pcb.append(('PAD_NET',k,dict(v,padNet=nets[ref][int(num)-1])))

    wires=defaultdict(list)
    labels={}
    def wire(net,*pts):
        wires[net].extend(zip(pts,pts[1:]))
    def track(net,x,y,u,v):
        add(pcb,'LINE',dict(items(old_p,'LINE')[0][1],netName=net,startX=mil(x),startY=mil(-y),
                            endX=mil(u),endY=mil(-v)))
    for net in sorted(set(pins(spec).values())):
        pcb.append(('NET',json.dumps(['NET',net],separators=(',',':')),deepcopy(items(old_p,'NET')[0][1])))
    prior=None
    for i,(depth,nf) in enumerate(spec,1):
        y=197+(i-1)*min(316,620//(len(spec)-1))
        g=y+133
        py=4.7+(i-1)*10
        gy=py+2.54
        text(125,y-44,f'CH{i}     /     {depth} STAGE'+('S' if depth==2 else '')+
             f'     /     10k + {nf}nF     /     {frequency(depth,nf):.3f} Hz',13)
        left,right='J'+str(2*i-1),'J'+str(2*i)
        part(left,'J1',235,y+10,4.5,py+1.27,nf)
        previous,previous_x=295,2.845
        ground=[(105,g),(365,g)]
        rail=[6.155,8.5]
        wire('GND',(295,y+20),(365,y+20),(365,g))
        for j in range(1,depth+1):
            rr,cc=f'R{i}{j}',f'C{i}{j}'
            rx=525+(j-1)*400 if depth==2 else 650
            cx=rx+188
            xr=11.5+8*(j-1) if depth==2 else 14.5
            xc=xr+4
            part(rr,'R1',rx,y,xr,py,nf)
            part(cc,'C1',cx,y+63,xc,py+.775,nf)
            net,end=nets[rr]
            wire(net,(previous,y),(rx-30,y))
            labels[net]=((previous+rx-30)//2,y-15)
            wire(end,(rx+30,y),(cx,y),(cx,y+33))
            wire('GND',(cx,y+93),(cx,g))
            ground.append((cx,g))
            track(net,previous_x,py,xr-.825,py)
            track(end,xr+.825,py,xc,py)
            track('GND',xc,py+1.55,xc,gy)
            rail.append(xc)
            previous,previous_x=cx,xc
        part(right,'J2',1450,y+10,29.5,py+1.27,nf)
        out=nets[right][0]
        wire(out,(previous,y),(1390,y))
        labels[out]=((previous+1390)//2,y-15)
        wire('GND',(1390,y+20),(1325,y+20),(1325,g))
        wire('GND',*ground,(1325,g))
        labels.setdefault('GND',(800,g+14))
        track(out,previous_x,py,27.845,py)
        rail.extend([31.155,33])
        for x,u in zip(rail,rail[1:]):
            track('GND',x,gy,u,gy)
        if prior:
            wire('GND',(105,prior[0]),(105,g))
            track('GND',33,prior[1],33,gy)
        prior=g,gy
        add(pcb,'VIA',dict(items(old_p,'VIA')[0][1],centerX=mil(8.5),centerY=mil(-gy)))
    label=next(v for _,v in items(old_s,'ATTR') if v['key']=='NET')
    for net,segs in wires.items():
        wid=add(page,'WIRE',dict(items(old_s,'WIRE')[0][1]))
        for (x,y),(u,v) in segs:
            add(page,'LINE',dict(items(old_s,'LINE')[0][1],lineGroup=wid,startX=x,startY=y,endX=u,endY=v))
        add(page,'ATTR',dict(label,parentId=wid,value=net,x=labels[net][0],y=labels[net][1],fontSize=10))
    if not legacy:reflow_a4(page,spec)
    def outline(edge):
        a,b=mil(edge),mil(-edge)
        x,y=mil(WIDTH-edge),mil(-height+edge)
        return [a,b,'L',x,b,x,y,a,y,a,b]
    for _,v in items(old_p,'POUR'):
        add(pcb,'POUR',dict(v,path=[outline(.5)]))
    add(pcb,'POLY',dict(items(old_p,'POLY')[0][1],path=outline(0)))
    return {k:doc[k] for kind in dict.fromkeys(k[0] for k in source) for k in doc if k[0]==kind}


def encode(doc,path):
    with TemporaryDirectory() as td:
        src=Path(td)/'CP99_C5_RC_c9830f9e5f8b.epro2'
        src.write_bytes(BASE.read_bytes())
        c.bridge.encode(src,doc,path)


def connectivity(doc,spec,board,*,expected=None):
    want=pins(spec) if expected is None else expected
    nodes={}
    edges=defaultdict(list)
    def point(x,y):return (round(x*M,5),round(y*M,5)) if board else (x,y)
    if board:
        src=c.bridge.pcb_of(doc)
        for ref,(b,f) in c.attrs(src).items():
            for _,p in items(doc['FOOTPRINT',f['Footprint']],'PAD'):
                nodes[ref+'.'+p['num']]=point(*quality.shift(b,p['centerX'],p['centerY']))
    else:
        src=c.page(doc)
        for uid,b in items(src,'COMPONENT'):
            f=c.children(src,uid)
            if 'Designator' not in f:continue
            sym=doc['SYMBOL',f['Symbol']]
            for k,p in items(sym,'PIN'):
                nodes[f['Designator']+'.'+c.children(sym,k)['Pin Number']]=point(b['x']+p['x'],b['y']+p['y'])
    check(nodes.keys()==want.keys() and len(set(nodes.values()))==len(nodes),'TERMINALS')
    for _,l in items(src,'LINE'):
        if board:check(l['layerId']==1,'LAYER')
        net=l['netName'] if board else c.children(src,l['lineGroup'])['NET']
        a=point(l['startX'],l['startY'])
        b=point(l['endX'],l['endY'])
        check(a!=b and (a[0]==b[0] or a[1]==b[1]),'AXIS')
        edges[net].append((a,b))
    check(set(edges)==set(want.values()),'NET_SET')
    seen=[]
    for net,pairs in edges.items():
        adj=defaultdict(set)
        for a,b in pairs:
            adj[a].add(b)
            adj[b].add(a)
            for n,x,y in seen:
                if net!=n:
                    check(any(max(a[i],b[i])<min(x[i],y[i]) or max(x[i],y[i])<min(a[i],b[i])
                              for i in (0,1)),'CROSS_NET')
            seen.append((net,a,b))
        stack=[pairs[0][0]]
        reach=set()
        while stack:
            a=stack.pop()
            if a in reach:continue
            reach.add(a)
            stack.extend(adj[a])
        terminals={nodes[p] for p in want if want[p]==net}
        check(reach==set(adj) and terminals<=reach,'OPEN_'+net)
        check(all(len(adj[a])>1 or a in terminals for a in adj),'STUB')
    if board:
        for _,v in items(src,'VIA'):
            check(any(point(v['centerX'],v['centerY']) in pair for pair in edges[v['netName']]),'VIA')
    return len(nodes)


def name(spec):
    return 'CP30R1_'+'_'.join(str(d)+str(n) for d,n in validate(spec))


def check_labels(doc):
    page=c.page(doc)
    boxes=[]
    for kind,_,v in page:
        if kind!='TEXT' and not (kind=='ATTR' and v['valueVisible'] and v['value']
                and v['key'] in ('NET','Nominal','Value','Designator')):continue
        box=quality.sheet_box(v)
        check(not any(quality.overlap(box,prior) for prior in boxes),'LABEL_COLLISION '+v['value'])
        boxes.append(box)
    for _,s in items(page,'LINE'):
        x,y,u,v=[s[k] for k in ('startX','startY','endX','endY')]
        bounds=(min(x,u)-.5,min(y,v)-.5,max(x,u)+.5,max(y,v)+.5)
        check(not any(quality.overlap(box,bounds) for box in boxes),'LABEL_WIRE')
    return len(boxes)


def generate(spec,legacy=False):
    import studio
    with TemporaryDirectory() as td:
        title=name(spec).replace('CP30R1_', 'CP30_') if legacy else name(spec)
        file=Path(td)/(title+'.epro2')
        encode(compose(spec,file.stem,legacy=legacy),file)
        counts=c.audit(file,pins(spec))
        doc=c.docs(file)
        counts['sheetPins']=connectivity(doc,spec,False)
        counts['boardPins']=connectivity(doc,spec,True)
        counts['sheetLabels']=check_labels(doc)
        issues=[]
        layout=quality.board_checks(doc,issues)
        check(not issues,'LAYOUT '+str(issues[:2]))
        raw=file.read_bytes()
        g=studio.geometry(file)
        g['silks']=native25.silk_positions(doc)
        rows=[]
        for ref,(b,f) in c.attrs(c.bridge.pcb_of(doc)).items():
            a=items(doc['DEVICE',f['Device']],'META')[0][1]['attributes']
            check(a['Nominal']==f['Nominal'] and a['Supplier']==f['Supplier'],'MATERIAL')
            rows.append(dict(ref=ref,model=a['Value'],supplier=a['Supplier'],value=a['Nominal']))
        return dict(file=file.name,archive=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest(),
                    spec=spec,hz=[frequency(*lane) for lane in spec],height=10*len(spec)+2,rows=rows,
                    counts=counts,layout=layout,geometry=g,diagram=dict(sheet18.view(doc),frame=native_frame(doc,not legacy)))


def recover(archive):
    # Only re-open our unchanged native exports. Compression, timestamps and member order can vary.
    import io,re,zipfile
    data=base64.b64decode(archive,validate=True)
    check(len(data)<=800000,'SIZE')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        check(len(z.infolist())==2 and all(x.file_size<3000000 and x.compress_type in (0,8)
            for x in z.infolist()),'ARCHIVE')
        title=json.loads(z.read('project2.json'))['title']
        check(re.fullmatch(r'CP30(?:R1)?_[12]1[05](?:_[12]1[05]){1,3}',title),'TITLE')
        obj=generate([[int(k[0]),int(k[1:])] for k in title.split('_')[1:]],legacy=title.startswith('CP30_'))
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(obj['archive']))) as ref:
            check(sorted(z.namelist())==sorted(ref.namelist()) and all(
                z.read(n)==ref.read(n) for n in ref.namelist()),'DRIFT')
    obj.update(archive=archive,sha256=hashlib.sha256(data).hexdigest())
    return obj
