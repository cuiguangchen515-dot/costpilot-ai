"""Assemble and read back a linked, schematic + PCB EDA Pro draft. Never a production authorization."""
import base64, io, json, zipfile
from tempfile import TemporaryDirectory
from pathlib import Path
from math import hypot, isfinite
from collections import Counter, defaultdict
from core_tools import items
import sheet_native as sn
from sheet_packages import mil
from intake_files import need, InputError
import planning
import pcb_router as rt
from bus_layout import gap, to_box

c=sn.c
WIDTH,HEIGHT=rt.W,rt.H
def mm(v):return round(v*.0254,5)
def xy(p,prefix=''):
    return (mm(p[prefix+'X' if prefix else 'x']),-mm(p[prefix+'Y' if prefix else 'y']))
def key(*args):return json.dumps(args,separators=(',',':'))

def bind(plan):
    need(not plan['release'] and not plan['approvedForFabrication'],'仅处理评审方案。')
    design=plan['design']
    parts,nets,notes=sn.compose(plan)
    spec=design['requirements']
    need(design['normalized']['board_mm']==dict(width=50,height=40,upperBound=False)
         and spec['layers'].replace(' ','')=='2层','仅支持明确指定的 50 × 40 mm 双层板。')
    need(plan['state']['vin']==[5,5] and spec['placement'].strip() in ('','USB-C 靠左侧'),
         '本版布局仅支持 5 V 输入、左侧 USB-C。请核对接口定位及供电。')
    need(not spec['extra'].strip() and not spec['materials'].strip(),'附加结构或物料约束尚未映射，请人工复核。')
    sn.pkg.prepare(parts)
    return parts,nets,notes

def labels(places,pads,size=(WIDTH,HEIGHT),antenna=rt.ANT):
    width,height=size
    # Keep text clear of all top pads and bodies. Fail if a label cannot fit.
    placed=[]
    for a in sorted(places,key=lambda a:(a['box'][2]-a['box'][0],a['ref'])):
        r=a['ref']
        l,t,u,b=a['box']
        x,y=(l+u)/2,(t+b)/2
        half=len(r)*.42+.16
        opts=[]
        for delta in (0,.6,-.6,1.2,-1.2,1.8,-1.8,2.4,-2.4):
            for off in (0,.65,1.3,2.0):
                opts+=[(x+delta,t-.78-off),(x+delta,b+.78+off),
                       (u+half+.22+off,y+delta),(l-half-.22-off,y+delta)]
        for x,y in opts:
            box=(x-half,y-.49,x+half,y+.49)
            if min(box[0],box[1],width-box[2],height-box[3])<.28:continue
            if any(rt.apart(box,o)<.12 for o in placed):continue
            if any(rt.apart(box,p['box'])<.12 for p in places):continue
            if antenna and rt.apart(box,antenna)<.12:continue
            a['label']=[round(x,3),round(y,3)]
            placed.append(box)
            break
        need('label' in a,'丝印空间不足 · '+r)

def make_doc(schematic,places,traces,vias,title,size=(WIDTH,HEIGHT)):
    template=c.bridge.pcb_of(c.docs(sn.TEMPLATE))
    skip={'COMPONENT','ATTR','NET','PAD_NET','LINE','VIA','POLY','POUR','POURED','RULE_SELECTOR'}
    pcb=[row for row in template if row[0] not in skip]
    meta=items(pcb,'META')[0][1]
    board,=[i for k,i in schematic if k=='BOARD']
    meta.update(title=title,board=board)
    def seed(typ):return items(template,typ)[0][1]
    def add(t,**v):return sn.add(pcb,t,dict(seed(t),**v))
    page=c.page(schematic)
    symbols={c.children(page,i)['Designator']:c.children(page,i) for i,_ in items(page,'COMPONENT')}
    for name in sorted({t['net'] for t in traces}):
        pcb.append(('NET',key('NET',name),dict(seed('NET'))))
    source=items(template,'COMPONENT')[0][0]
    for index,a in enumerate(places,1):
        ref=a['ref'];prop=symbols[ref];fid=prop['Footprint']
        prop=dict(items(schematic['DEVICE',prop['Device']],'META')[0][1]['attributes'],**prop)
        loc={'Unique ID':prop['Unique ID'],'Channel ID':'$1ie'+str(index)}
        i=add('COMPONENT',attrs=loc,x=mil(a['x']),y=mil(-a['y']),angle=a['angle'])
        for _,v in items(template,'ATTR'):
            if v.get('parentId')!=source:continue
            field=v['key']
            attr=dict(v,parentId=i,value=prop.get(field,''),x=mil(a['x']),y=mil(-a['y']))
            if field=='Designator':
                x,y=a['label']
                attr.update(x=mil(x),y=mil(-y),angle=0,fontSize=mil(.79),strokeWidth=mil(.13),valueVisible=True)
            sn.add(pcb,'ATTR',attr)
        for pin,pad in items(schematic['FOOTPRINT',fid],'PAD'):
            n=pad['num']
            pcb.append(('PAD_NET',key('PAD_NET',i,n,pin),dict(seed('PAD_NET'),padNet=a['map'][n])))
    for t in traces:
        add('LINE',netName=t['net'],layerId=t['layer'],width=mil(t['width']),
            startX=mil(t['x']),startY=mil(-t['y']),endX=mil(t['u']),endY=mil(-t['v']))
    for h in vias:
        add('VIA',netName=h['net'],centerX=mil(h['x']),centerY=mil(-h['y']),
            viaDiameter=mil(rt.VIA),holeDiameter=mil(rt.DRILL))
    add('POLY',path=outline(size))
    doc={k:v for k,v in schematic.items() if k[0]!='CONFIG'}
    doc['PCB',sn.sha((title+'/pcb').encode())[:16]]=pcb
    doc['CONFIG','CONFIG']=schematic['CONFIG','CONFIG']
    return doc

def outline(size=(WIDTH,HEIGHT)):
    w,h=mil(size[0]),mil(-size[1])
    return [0,0,'L',w,0,w,h,0,h,0,0]

def copper(pads,tracks,vias,nets,size=(WIDTH,HEIGHT),antenna=rt.ANT):
    width,height=size
    # Union by actual copper contact, including each repeated pad and both via faces.
    # Rectangular pads, round-ended tracks, circular vias. No reliance on router paths.
    objects=[]
    for p in pads:
        r=rt.rect(p)
        objects.append((p['net'],0 if p['through'] else 1,r,None,None,0,'pad'))
    for t in tracks:
        a,b=(t['x'],t['y']),(t['u'],t['v'])
        radius=t['width']/2
        need(t['layer'] in (1,2) and a!=b and t['net'] in nets and
             abs(t['width']-rt.thickness(t['net']))<.0001,'线宽、网络或图层不一致。')
        box=(min(a[0],b[0])-radius,min(a[1],b[1])-radius,max(a[0],b[0])+radius,max(a[1],b[1])+radius)
        objects.append((t['net'],t['layer'],box,a,b,radius,'trace'))
    for v in vias:
        x,y=v['x'],v['y'];r=rt.VIA/2
        need(v['net'] in nets,'过孔网络异常。')
        objects.append((v['net'],0,(x-r,y-r,x+r,y+r),(x,y),(x,y),r,'via'))
    parent=list(range(len(objects)))
    def root(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    minimum=1.
    for i,(n,l,box,a,b,r,typ) in enumerate(objects):
        need(all(map(isfinite,box)) and min(box[0],box[1],width-box[2],height-box[3])>=.29,'铜超出板边余量。')
        if antenna:
            clearance=rt.apart(box,antenna) if not a else to_box(a,b,antenna)-r
            need(clearance>.05,'天线区域存在铜。')
        for j in range(i):
            m,k,other,u,v,s,kind=objects[j]
            if (l and k and l!=k) or rt.apart(box,other)>.99:continue
            if not a and not u:
                space=rt.apart(box,other)
            elif not a:space=to_box(u,v,box)-s
            elif not u:space=to_box(a,b,other)-r
            else:space=gap(a,b,u,v)-s-r
            if typ=='via' and kind=='pad':need(space>.02,'过孔压焊盘。')
            if typ=='via' and kind=='via':need(space>.02,'过孔重合。')
            if n and n==m:
                if space<=.00001:parent[root(i)]=root(j)
            else:
                minimum=min(minimum,space)
                need(space>=.15999,'异网铜间距不足 · '+str((n,m,round(space,4))))
    groups=defaultdict(set)
    for j,obj in enumerate(objects):
        if obj[0]:groups[obj[0]].add(root(j))
    need(set(groups)==set(nets),'板上网络集合变化。')
    split=[n for n,ids in groups.items() if len(ids)!=1]
    need(not split,'存在未接铜段或未连接焊盘 · '+', '.join(split))
    return round(minimum,4)

def audit(doc,parts,nets,places,size=(WIDTH,HEIGHT),antenna=rt.ANT):
    sch={k:v for k,v in doc.items() if k[0]!='PCB'}
    sn.audit(sch,parts,nets)
    pc=c.bridge.pcb_of(doc)
    bid,=[i for k,i in sch if k=='BOARD']
    need(items(pc,'META')[0][1]['board']==bid,'板与原理图未绑定。')
    polys=items(pc,'POLY')
    need(len(polys)==1 and polys[0][1]['layerId']==11 and polys[0][1]['path']==outline(size),'板框变化。')
    need({json.loads(i)[1] for i,v in items(pc,'NET')}==set(nets),'PCB 网络清单不一致。')
    need({k for k,_,_ in pc}<=set(t for t,i,v in c.bridge.pcb_of(c.docs(sn.TEMPLATE)))-
         {'POUR','RULE_SELECTOR'},'PCB 包含未审核对象。')
    page=c.page(sch)
    table={c.children(page,i)['Designator']:c.children(page,i) for i,_ in items(page,'COMPONENT')}
    mappings={tuple(json.loads(i)[1:]):v['padNet'] for i,v in items(pc,'PAD_NET')}
    need(len(mappings)==len(items(pc,'PAD_NET')),'焊盘绑定重复。')
    partmap={a['ref']:a for a in places}
    pads=[];tracks=[];vias=[]
    need(len(items(pc,'COMPONENT'))==len(places),'器件数量不一致。')
    for i,inst in items(pc,'COMPONENT'):
        f=c.children(pc,i);ref=f['Designator'];source=table.pop(ref)
        place=partmap[ref]
        need(all(f[k]==source[k] for k in ('Device','Footprint','Name','Nominal')) and
             inst['attrs']['Unique ID']==source['Unique ID'],'原理图绑定变化 · '+ref)
        expected=items(sch['DEVICE',source['Device']],'META')[0][1]['attributes']
        need(f['Description']==expected['Description'],'器件描述未同步 · '+ref)
        need(inst['layerId']==1 and xy(inst)==(round(place['x'],5),round(place['y'],5))
             and inst['angle']==place['angle'],'元件位置变化 · '+ref)
        for id,pad in items(doc['FOOTPRINT',f['Footprint']],'PAD'):
            n=pad['num'];net=mappings.pop((i,n,id))
            need(net==place['map'][n],'网络不匹配 · '+ref+'.'+n)
            padsize=pad['defaultPad']
            x,y,w,h=rt.transform(*xy(inst),inst['angle'],mm(pad['centerX']),mm(pad['centerY']),
                                 mm(padsize['width']),mm(padsize['height']))
            pads.append(dict(ref=ref,num=n,net=net,x=x,y=y,w=w,h=h,through=pad['layerId']==12))
    need(not (mappings or table),'存在未配对的器件或焊盘。')
    for _,v in items(pc,'LINE'):
        x,y=xy(v,'start');u,t=xy(v,'end')
        tracks.append(dict(net=v['netName'],layer=v['layerId'],x=x,y=y,u=u,v=t,width=mm(v['width'])))
    rule,=[v['ruleContext'] for k,v in items(pc,'RULE') if json.loads(k)[-1]=='viaSize']
    for _,v in items(pc,'VIA'):
        inside=v['holeDiameter']/2
        annular=v['viaDiameter']/2-inside
        need(rule['minInner']<=inside<=rule['maxInner'] and rule['minRadius']<=annular<=rule['maxRadius'],
             '过孔尺寸不符合工程规则。')
        need(v['layerId']==12 and mm(v['viaDiameter'])==rt.VIA and mm(v['holeDiameter'])==rt.DRILL,'过孔规格变化。')
        x,y=xy(v,'center')
        vias.append(dict(x=x,y=y,net=v['netName']))
    clearance=copper(pads,tracks,vias,nets,size,antenna)
    return dict(parts=places,pads=pads,tracks=tracks,vias=vias,nets=nets,minGap=clearance,
                length=round(sum(hypot(t['x']-t['u'],t['y']-t['v']) for t in tracks),2),
                antenna=antenna,width=size[0],height=size[1],unconnected=0,
                layers=2,quoteStatus='INCOMPLETE',release=False,nativeDRC='NOT_RUN',
                approvedForFabrication=False,readyForAutomaticRouting=False)

def run(body):
    plan=planning.run({'saved':body['saved']})['plan']
    need(plan==body['saved'],'方案已变化，请重新复算。')
    parts,nets,notes=bind(plan)
    places,pads=rt.place(parts)
    labels(places,pads)
    for loc,a in zip(places,parts):
        loc['map']={p['num']:p['net'] for p in a['pins']}
    canvas=sn.layout(parts)
    stamp=plan['digest'][:12].upper()
    title='CP_PCB_R1_'+stamp
    if 'archive' in body:
        try:
            need(len(body['archive'])<=2_000_000,'文件超出本版回读范围。')
            raw=base64.b64decode(body['archive'],validate=True)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                need(len(z.infolist())==2 and sum(e.file_size for e in z.infolist())<=5_000_000
                     and set(z.namelist())=={'project2.json',title+'.epru'},'请选择当前方案的工作台 PCB 原始工程。')
            doc=c.bridge.docs(io.BytesIO(raw))
            need(len(c.bridge.pcb_of(doc))<2000,'工程超出范围。')
            result=audit(doc,parts,nets,places)
            need(sn.sha(raw)==body.get('expected'),'工程文件字节变化，请核对是否选错文件。')
        except InputError:raise
        except Exception:raise InputError('工程不完整或格式不符，无法复核。')
        return dict(checked=dict(digest=plan['digest'],sha256=sn.sha(raw),pads=len(result['pads'])))
    tracks,vias=rt.generate(pads)
    schematic=sn.build('CP_SCH_R1_'+stamp,parts,canvas)
    doc=make_doc(schematic,places,tracks,vias,title)
    with TemporaryDirectory() as tmp:
        dest=Path(tmp)/(title+'.epro2')
        c.bridge.encode(sn.TEMPLATE,doc,dest)
        raw=dest.read_bytes()
    result=audit(c.bridge.docs(io.BytesIO(raw)),parts,nets,places)
    result.update(schema='costpilot.layout-review/1',digest=plan['digest'],filename=title+'.epro2',
        sha256=sn.sha(raw),notes=notes,tier=plan['selected'],
        review=['仅验证图面铜连通和基本几何，未进行嘉立创 DRC。未铺铜，回流路径、阻抗、载流和散热待核实。',
                '候选封装未获制造确认。请复核 USB4125 开槽、板厚、外壳接地、模组天线净空和热焊盘工艺。',
                '请检查开关电源环路、按键及接口机械干涉。报价沿用原方案，不含本板制板与组装费用。'])
    return dict(board=result,archive=base64.b64encode(raw).decode('ascii'))
