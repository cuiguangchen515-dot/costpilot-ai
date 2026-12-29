"""Editable EDA Pro schematic records; the S81 template supplies record shapes only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import defaultdict
import base64, hashlib, io, zipfile
import core_tools as c
from core_tools import items
from intake_files import need
from sheet_logic import compose
import sheet_packages as pkg
import planning

TEMPLATE=Path(__file__).with_name('templates')/'CP73_MCU_NATIVE.epro2'
HEADS=['POWER','CONTROLLER','BUS / SENSOR','LOCAL I/O']
sha=lambda data:hashlib.sha256(data).hexdigest()


def layout(parts):
    # One 360-unit lane per function. All pin centres stay on a 10-unit grid.
    heads=[]
    for index,col in enumerate(sorted({a['col'] for a in parts})):
        x=200+index*360
        heads.append(dict(x=x-155,y=84,title=f'{col+1:02}   '+HEADS[col]))
        y=110
        for a in (a for a in parts if a['col']==col):
            simple=a['kind']!='block'
            count=(len(a['pins'])+1)//2
            h=10 if simple else count*10+10
            y+=h+30
            a.update(x=x,y=y,h=h,w=15 if simple else 70)
            for j,p in enumerate(a['pins']):
                side=-1 if j<count else 1
                p.update(x=side*(30 if simple else 90),y=(j%count)*20-(count-1)*10,side=side)
            y+=h+30
    return dict(heads=heads,width=len(heads)*360+40,height=max(a['y']+a['h'] for a in parts)+62)


def add(rows,typ,obj):
    id='ie'+str(len(rows)+100)
    if 'zIndex' in obj:obj['zIndex']=len(rows)
    rows.append((typ,id,obj))
    return id


def component(lib,seed,a,name):
    original=lib['SYMBOL',seed['Symbol']]
    s=[t for t in original if t[0] in ('PART','CANVAS','POLY','RECT')]
    if a['kind']=='block':
        s=[(t,k,dict(v,dotX1=-70,dotX2=70,dotY1=-a['h'],dotY2=a['h']) if t=='RECT' else v)
           for t,k,v in s]
    pin0,sample=items(original,'PIN')[0]
    for p in a['pins']:
        x,y,side=p['x'],p['y'],p['side']
        id=add(s,'PIN',dict(sample,x=x,y=y,rotation=0 if side<0 else 180,length=abs(x)-a['w']))
        for _,attr in items(original,'ATTR'):
            if attr.get('parentId')!=pin0:continue
            key=attr['key']
            row=dict(attr,parentId=id)
            if key in ('Pin Name','Pin Number'):
                label=key=='Pin Name'
                row.update(value=p['label'] if label else p['num'])
                if a['kind']=='block':
                    row.update(x=side*(64 if label else 80),y=y if label else y-6,
                               align=('LEFT_MIDDLE' if side<0 else 'RIGHT_MIDDLE') if label else 'CENTER_MIDDLE',
                               fontSize=9 if label else 7,valueVisible=True)
            add(s,'ATTR',row)
        if p['ncReason']:
            attr=next(v for _,v in items(original,'ATTR') if v['key']=='Pin Type')
            add(s,'ATTR',dict(attr,parentId=id,key='NO_CONNECT',value='yes',keyVisible=False,valueVisible=False))
    prefix=a['ref'].rstrip('0123456789')+'?'
    attrs=dict(Name=name,Designator=prefix,Value=a['value'])
    for _,v in items(original,'ATTR'):
        if v.get('parentId')=='1' and v['key'] in attrs:
            q=dict(v,value=attrs[v['key']])
            if q.get('y') is not None:q.update(y=(-1 if v['key']=='Designator' else 1)*(a['h']+14))
            add(s,'ATTR',q)
    s.append(('META','META',dict(items(original,'META')[0][1],title=name)))
    return s,attrs


def build(title,parts,canvas):
    lib=c.docs(TEMPLATE)
    old=c.page(lib)
    seeds={c.children(old,i).get('Designator'):(inst,c.children(old,i)) for i,inst in items(old,'COMPONENT')}
    def uid(s):return sha((title+'/'+s).encode())[:16]
    doc={}
    page=[('CANVAS','CANVAS',dict(originX=0,originY=0))]
    def note(x,y,value,size):
        add(page,'TEXT',dict(items(old,'TEXT')[0][1],x=x,y=y,value=value,fontSize=size))
    note(45,43,title+'   /   LOGIC DRAFT   /   CANDIDATE PACKAGES',15)
    for head in canvas['heads']:note(head['x'],head['y'],head['title'],13)
    tag=next(q for _,q in items(old,'ATTR') if q['key']=='NET')
    instance=seeds['U1'][0]
    sample=next(i for i,v in items(old,'COMPONENT') if v==instance)
    base=lib['FOOTPRINT',items(lib['DEVICE',seeds['R1'][1]['Device']],'META')[0][1]['attributes']['Footprint']]
    for a in parts:
        fid=uid(a['package'])
        if ('FOOTPRINT',fid) not in doc:doc['FOOTPRINT',fid]=pkg.footprint(base,a)
        ref,x,y=a['ref'],a['x'],a['y']
        sid,did,key=[uid(k+ref) for k in ('sym','dev','uid')]
        name='CP_'+ref+'_'+sid[:6]
        seed=seeds[{'cap':'C1','res':'R1','block':'U1'}[a['kind']]][1]
        sym,props=component(lib,seed,a,name)
        doc['SYMBOL',sid]=sym
        props.update(Symbol=sid,Nominal=a['value'],Supplier='UNBOUND',Description='Logic draft',
                     Footprint=fid,**{'Add into BOM':'yes','Origin Footprint':'CostPilot:'+a['package']})
        meta=dict(items(lib['DEVICE',seed['Device']],'META')[0][1],title=name,attributes=props)
        doc['DEVICE',did]=[('META','META',meta)]
        obj=add(page,'COMPONENT',dict(instance,x=x,y=y,attrs={'Unique ID':key}))
        values=dict(props,Device=did,Designator=ref,Footprint=fid,**{'Unique ID':key})
        for _,v in items(old,'ATTR'):
            if v['parentId']!=sample:continue
            attr=v['key']
            visible=attr in ('Designator','Value')
            dy=a['h']+13
            add(page,'ATTR',dict(v,parentId=obj,value=values[attr],valueVisible=visible,
                x=x,y=y+(-dy if attr=='Designator' else dy) if visible else y,
                align='CENTER_MIDDLE',fontSize=11 if visible else 7))
        for pin in a['pins']:
            if not pin['net']:continue
            group=add(page,'WIRE',dict(items(old,'WIRE')[0][1]))
            u,h=x+pin['x'],y+pin['y']
            end=u+pin['side']*60
            add(page,'LINE',dict(items(old,'LINE')[0][1],lineGroup=group,startX=u,startY=h,endX=end,endY=h))
            add(page,'ATTR',dict(tag,parentId=group,value=pin['net'],x=(u+end)//2,y=h-7,
                                 fontSize=9,valueVisible=True,align='CENTER_MIDDLE'))
    doc['BOARD',uid('board')]=[('META','META',dict(title=title,zIndex=-1))]
    doc['SCH',uid('sch')]=[('META','META',dict(title=title,board=uid('board'),source='',zIndex=-1))]
    page.append(('META','META',dict(title=title,schematic=uid('sch'),source='',zIndex=1)))
    doc['SCH_PAGE',uid('page')]=page
    doc['CONFIG','CONFIG']=lib['CONFIG','CONFIG']
    return {k:doc[k] for kind in ('SYMBOL','FOOTPRINT','DEVICE','BOARD','SCH','SCH_PAGE','CONFIG') for k in doc if k[0]==kind}


def audit(doc,parts,nets):
    """Read actual symbol pin tips and attributed wire endpoints, independent of IDs."""
    need(not any(k=='PCB' for k,_ in doc),'仅检查不含 PCB 的原理图。')
    page=c.page(doc)
    table={a['ref']:a for a in parts}
    seen=set()
    terminals={}
    def xy(x,y):return round(x,4),round(y,4)
    for i,ins in items(page,'COMPONENT'):
        fields=c.children(page,i)
        ref=fields.get('Designator')
        need(ref in table and ref not in seen,'位号缺失、重复或增加。')
        seen.add(ref)
        a=table[ref]
        symbol=doc['SYMBOL',fields['Symbol']]
        dev=items(doc['DEVICE',fields['Device']],'META')[0][1]['attributes']
        need(fields['Value']==a['value'] and dev['Symbol']==fields['Symbol'] and
             not ins['rotation'] and not ins['isMirror'],'属性或方向发生变化 · '+ref)
        pkg.check_binding(doc,a,dev,fields)
        expected={p['num']:p for p in a['pins']}
        for pid,pin in items(symbol,'PIN'):
            data=c.children(symbol,pid)
            n=data['Pin Number']
            p=expected.pop(n)
            need(data['Pin Name']==p['label'],'引脚定义变化 · '+ref+'.'+n)
            need(data.get('NO_CONNECT','no')==('yes' if p['ncReason'] else 'no'),'未接标记异常 · '+ref+'.'+n)
            point=xy(ins['x']+pin['x'],ins['y']+pin['y'])
            need(point not in terminals,'引脚坐标重叠')
            terminals[point]=ref+'.'+n
        need(not expected,'引脚缺失 · '+ref)
    need(seen==set(table),'元件数量不一致')
    wires={i:c.children(page,i)['NET'] for i,_ in items(page,'WIRE')}
    found=defaultdict(list)
    segments=defaultdict(list)
    for _,v in items(page,'LINE'):
        name=wires.pop(v['lineGroup'])
        start=xy(v['startX'],v['startY'])
        end=xy(v['endX'],v['endY'])
        need(start[1]==end[1] and start!=end,'线段结构变化')
        left,right=sorted((start[0],end[0]))
        row=segments[start[1]]
        need(not any(lo<=right and hi>=left for lo,hi in row),'线段重叠')
        row.append((left,right))
        pts=[pt for pt in terminals if pt[1]==start[1] and left<=pt[0]<=right]
        need(len(pts)==1 and pts[0] in (start,end),'网络端点未落在唯一引脚 · '+name)
        found[name].append(terminals[pts[0]])
    need(not wires and {k:sorted(v) for k,v in found.items()}=={k:sorted(v) for k,v in nets.items()},
         '引脚网络与当前方案不一致。')
    return sum(map(len,found.values()))


def verify(raw,parts,nets):
    stream=io.BytesIO(raw)
    with zipfile.ZipFile(stream) as z:
        entries=z.infolist()
        need(len(entries)<=10 and sum(q.file_size for q in entries)<=6_000_000 and
             all(q.compress_type in (0,8) for q in entries),'工程体积或结构超出检查范围。')
    stream.seek(0)
    return audit(c.bridge.docs(stream),parts,nets)


def run(body):
    plan=planning.run({'saved':body['saved']})['plan']
    need(plan==body['saved'],'方案派生数据不一致，请用工作台重新打开并复算。')
    parts,nets,notes=compose(plan)
    pkg.prepare(parts)
    canvas=layout(parts)
    title='CP_SCH_R1_'+plan['digest'][:12].upper()
    if 'archive' in body:
        try:
            need(len(body['archive'])<=2_000_000,'工程过大')
            raw=base64.b64decode(body['archive'],validate=True)
            count=verify(raw,parts,nets)
        except Exception as exc:
            from intake_files import InputError
            if isinstance(exc,InputError):raise
            raise InputError('无法确认该文件的元件和端点，请用原始 .epro2 复核。')
        return dict(checked=dict(sha256=sha(raw),pins=count,digest=plan['digest']))
    doc=build(title,parts,canvas)
    with TemporaryDirectory() as tmp:
        target=Path(tmp)/(title+'.epro2')
        c.bridge.encode(TEMPLATE,doc,target)
        raw=target.read_bytes()
    count=verify(raw,parts,nets)
    sheet=dict(schema='costpilot.schematic-draft/2',digest=plan['digest'],filename=title+'.epro2',
               sha256=sha(raw),release=False,quoteStatus='INCOMPLETE',approvedForFabrication=False,
               readyForAutomaticRouting=False,nativeERC='NOT_RUN',parts=parts,nets=nets,
               pins=count,notes=notes,canvas=canvas)
    return dict(sheet=sheet,archive=base64.b64encode(raw).decode('ascii'))
