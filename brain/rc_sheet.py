"""C3 single-sheet layout for the locked RC family. Only calibrated channel metadata changes on the board."""
from collections import Counter, defaultdict
from copy import deepcopy
import math

import core_tools as c
from core_tools import check, items

REV = 'S9.9 C3'
HEADING = 'COSTPILOT    /    ' + REV + '    /    RC LOW-PASS'
POSE = {'J1': (240, 310), 'R1': (480, 300), 'C1': (650, 390), 'J2': (930, 310)}
# Each leg ends at a pin, a bend or a true three-way vertex. No label-only connections.
RUNS = {
    'IN':  [(300,300,450,300)],
    'OUT': [(510,300,650,300),(650,300,870,300),(650,300,650,360)],
    'GND': [(300,320,355,320),(355,320,355,480),(355,480,650,480),
            (650,480,815,480),(815,480,815,320),(815,320,870,320),(650,420,650,480)]
}
LABELS = {'IN':(375,287),'OUT':(760,287),'GND':(585,495)}
TEXT = {'J1':((240,270),(240,350)), 'J2':((930,270),(930,350)),
        'R1':((480,274),(480,327)), 'C1':((683,381),(683,400))}
PINS = {'J1.1':'IN','J1.2':'GND','R1.1':'IN','R1.2':'OUT',
        'C1.1':'OUT','C1.2':'GND','J2.1':'OUT','J2.2':'GND'}


def single(seq):
    value, = seq
    return value


def active(doc):
    return any(v['value']==HEADING for _,v in items(c.page(doc),'TEXT'))


def frame(doc):
    sheet=c.page(doc)
    fid=single(i for i,v in items(sheet,'COMPONENT') if v['partId'].startswith('default'))
    attrs=c.children(sheet,fid)
    symbol=doc['SYMBOL',attrs['Symbol']]
    device=single(v for _,v in items(doc['DEVICE',attrs['Device']],'META'))['attributes']
    sheet_fields=c.unique((v['key'],v) for _,v in items(sheet,'ATTR') if v['parentId']==fid)
    symbol_fields=c.unique((v['key'],v) for _,v in items(symbol,'ATTR') if v['key'] in ('File','Title','Rev'))
    return sheet_fields,symbol_fields,device


def caption(doc):
    from engineering import metric
    hz=metric(doc,'RC')['value']
    return f'TARGET  1060 Hz     /     IDEAL  {hz:.3f} Hz     /     27 x 16 mm'


def stamp(doc,title,*,verify=False):
    page,symbol,device=frame(doc)
    def put(obj,key,value):
        if verify:
            check(obj[key]==value,'C3_FRAME_'+key)
        else:
            obj[key]=value
    for key,value in [('File',title),('Title','RC low-pass filter'),('Rev',REV)]:
        for attrs in (page,symbol):
            put(attrs[key],'value',value)
        put(device,key,' '+value)
    text=dict(items(c.page(doc),'TEXT'))
    put(text['ie51'],'value',HEADING)
    put(text['ie52'],'value',caption(doc))


# Observed on CP99_C3_RC in Pro web V4.1.128 (schematic.enet).
# This is a calibration for one locked page, not a general numbering rule.
# Page instance, designator, stable Unique ID, template channel, native channel.
CHANNELS = (
    ('ie53','J1','51bfc0e5166a1c40','$1ie10','$1ie2'),
    ('ie63','R1','353b166cc2dee846','$1ie11','$1ie3'),
    ('ie73','C1','b4693cfd16d534cd','$1ie12','$1ie4'),
    ('ie83','J2','1fb9863844ab5169','$1ie13','$1ie5'),
)


def channels(doc, *, bind=False):
    sheet=c.page(doc)
    instances=items(sheet,'COMPONENT')
    check([i for i,_ in instances]==['ie0']+[row[0] for row in CHANNELS]
          and instances[0][1]['partId'].startswith('default'),'C3_CHANNEL_ORDER')
    board=c.attrs(c.bridge.pcb_of(doc))
    check(set(board)==set(POSE),'C3_CHANNEL_REFS')
    pending=[]
    for key,ref,uid,old,new in CHANNELS:
        fields=c.children(sheet,key)
        attrs=board[ref][0]['attrs']
        check(fields.get('Designator')==ref and fields.get('Unique ID')==uid
              and attrs.get('Unique ID')==uid,'C3_CHANNEL_OWNER '+ref)
        check(attrs.get('Channel ID')==(old if bind else new),'C3_CHANNEL_ID '+ref)
        pending.append((attrs,new))
    if bind:
        for attrs,new in pending:
            attrs['Channel ID']=new


def layout(doc,title):
    from engineering import slot
    sheet=c.page(doc)
    original=deepcopy(c.bridge.pcb_of(doc))
    parts={i:c.children(sheet,i).get('Designator') for i,v in items(sheet,'COMPONENT')}
    keep={i for i,v in items(sheet,'COMPONENT') if v['partId'].startswith('default') or parts[i] in POSE}
    check(len(keep)==5 and len(parts)==13 and len(items(sheet,'WIRE'))==8,'C3_TEMPLATE')
    prototypes={t:deepcopy(items(sheet,t)[0][1]) for t in ('WIRE','LINE')}
    net=deepcopy(next(v for _,v in items(sheet,'ATTR') if v['key']=='NET'))
    sheet[:]=[(t,i,v) for t,i,v in sheet if t not in ('WIRE','LINE')
              and (t!='COMPONENT' or i in keep) and (t!='ATTR' or v['parentId'] in keep)]
    for i,v in items(sheet,'COMPONENT'):
        ref=parts[i]
        if ref not in POSE:
            continue
        x,y=POSE[ref]
        v.update(x=x,y=y)
        for _,a in items(sheet,'ATTR'):
            if a['parentId']!=i:
                continue
            if a['x'] is not None:
                a.update(x=x,y=y)
            k=a['key']
            a['valueVisible']=k in ('Designator','Nominal')
            if a['valueVisible']:
                px,py=TEXT[ref][int(k=='Nominal')]
                a.update(x=px,y=py,align='CENTER_MIDDLE',fontSize=12 if k=='Designator' else 10,
                         fontWeight=(k=='Designator'),rotation=0)
    # Keep C1 instance unrotated. Explicit pin endpoints avoid inferring the pin order
    # from a rotated instance. Only this RC symbol's drawing is turned on the sheet.
    sym=doc['SYMBOL',slot(doc,'C1')[0]['Symbol']]
    check(len(items(sym,'POLY'))==4 and len(items(sym,'PIN'))==2,'C3_CAP')
    for _,poly in items(sym,'POLY'):
        for pt in poly['points']:
            pt['x'],pt['y']=-pt['y'],pt['x']
    for i,pin in items(sym,'PIN'):
        num=c.children(sym,i)['Pin Number']
        check((pin['x'],pin['y'])==((-30,0) if num=='1' else (30,0)),'C3_PIN_ORDER')
        pin.update(x=0,y=pin['x'],rotation=270 if num=='1' else 90)
    n=0
    for j,(name,segments) in enumerate(RUNS.items()):
        index=93+2*j
        wid='ie'+str(index)
        sheet.append(('WIRE',wid,dict(prototypes['WIRE'],zIndex=index)))
        for x,y,u,v in segments:
            sheet.append(('LINE','line'+str(n),dict(prototypes['LINE'],lineGroup=wid,
                          startX=x,startY=y,endX=u,endY=v)))
            n+=1
        x,y=LABELS[name]
        sheet.append(('ATTR','ie'+str(index+1),dict(net,parentId=wid,value=name,x=x,y=y,
                      zIndex=index+1,fontSize=9,valueVisible=True)))
    text=dict(items(sheet,'TEXT'))
    text['ie51'].update(fontSize=16,fontWeight=True,x=90,y=110)
    text['ie52'].update(fontSize=10,x=90,y=138)
    stamp(doc,title)
    check(c.bridge.pcb_of(doc)==original,'C3_PCB_DRIFT')
    channels(doc,bind=True)
    return audit(doc)


def audit(doc):
    """Trace every physical sheet segment from pin coordinates and check actual PCB pads."""
    from engineering import slot
    s=c.page(doc)
    check(active(doc),'C3_HEADING')
    name=single(v['title'] for _,v in items(s,'META'))
    stamp(doc,name,verify=True)
    check(all(single(v['title'] for _,v in items(rows,'META'))==name
              for (kind,_),rows in doc.items() if kind in ('BOARD','SCH','PCB')),'C3_TITLE')
    pins={}
    check(len(items(s,'COMPONENT'))==5,'C3_SYMBOL_COUNT')
    channels(doc)
    for i,part in items(s,'COMPONENT'):
        if part['partId'].startswith('default'):
            continue
        ref=c.children(s,i)['Designator']
        check(ref in POSE and part['rotation']==0 and not part['isMirror'],'C3_ORIENTATION')
        check((part['x'],part['y'])==POSE[ref],'C3_PLACEMENT')
        props,attrs,_,_=slot(doc,ref)
        for j,key in enumerate(('Designator','Nominal')):
            check((attrs[key]['x'],attrs[key]['y'])==TEXT[ref][j],'C3_TEXT_POSE')
        for key in ('Designator','Nominal'):
            check(attrs[key]['valueVisible'] and attrs[key]['value']==(ref if key=='Designator'
                  else props['Nominal']),'C3_LABEL')
        lib=doc['SYMBOL',props['Symbol']]
        for p,pin in items(lib,'PIN'):
            number=c.children(lib,p)['Pin Number']
            if ref=='C1':
                check(pin['rotation']=={'1':270,'2':90}.get(number) and
                      pin['length']==15,'C3_CAP_PIN')
            key=ref+'.'+number
            point=(part['x']+pin['x'],part['y']+pin['y'])
            check(key not in pins and point not in pins.values(),'C3_DUPLICATE_PIN')
            pins[key]=point
    check(set(pins)==set(PINS),'C3_PIN_SET')
    labels=c.unique((v['parentId'],v['value']) for _,v in items(s,'ATTR') if v['key']=='NET')
    check(set(labels)=={i for i,_ in items(s,'WIRE')} and
          Counter(labels.values())==Counter(RUNS.keys()),'C3_NET_SET')
    for _,v in items(s,'ATTR'):
        if v['key']=='NET':
            check(v['valueVisible'] and (v['x'],v['y'])==LABELS[v['value']],'C3_NET_LABEL')
    graph=defaultdict(set)
    at={}
    edges=Counter()
    for _,v in items(s,'LINE'):
        net=labels[v['lineGroup']]
        a=(v['startX'],v['startY'])
        b=(v['endX'],v['endY'])
        check((a[0]==b[0]) != (a[1]==b[1]),'C3_ORTHOGONAL')
        for u,w in ((a,b),(b,a)):
            check(at.setdefault(u,net)==net and w not in graph[u],'C3_SHORT_OR_DUPLICATE')
            graph[u].add(w)
        edges[net,tuple(sorted((a,b)))]+=1
    expected=Counter((k,tuple(sorted(((x,y),(u,v))))) for k,runs in RUNS.items() for x,y,u,v in runs)
    check(edges==expected,'C3_SEGMENTS')
    check({point for point,vs in graph.items() if len(vs)==1}==set(pins.values()),'C3_DANGLING')
    for net in RUNS:
        nodes={p for p,n in at.items() if n==net}
        todo=[next(iter(nodes))]
        seen=set()
        while todo:
            p=todo.pop()
            if p not in seen:
                seen.add(p)
                todo.extend(graph[p]-seen)
        check(seen==nodes,'C3_DISCONNECTED')
    mapping={ref:at[p] for ref,p in pins.items()}
    check(mapping==PINS==c.pin_map(c.bridge.pcb_of(doc)),'C3_PIN_NET')
    return dict(pinMap=mapping,segments=len(edges),nets=len(labels),
                junctions=sum(len(v)==3 for v in graph.values()))

def preview(doc):
    """Data for the compact workbench view, from the re-opened archive only."""
    from engineering import metric
    info=audit(doc)
    sheet=c.page(doc)
    names={v['parentId']:v['value'] for _,v in items(sheet,'ATTR') if v['key']=='NET'}
    lines=[]
    points=Counter()
    for _,v in items(sheet,'LINE'):
        a,b=(v['startX'],v['startY']),(v['endX'],v['endY'])
        net=names[v['lineGroup']]
        lines.append([*a,*b,net])
        points[(*a,net)]+=1
        points[(*b,net)]+=1
    rects,strokes,labels,pins=[],[],[],[]
    for i,v in items(sheet,'COMPONENT'):
        a=c.children(sheet,i)
        ref=a.get('Designator')
        if ref not in POSE:
            continue
        lib=doc['SYMBOL',a['Symbol']]
        x,y=v['x'],v['y']
        for _,r in items(lib,'RECT'):
            rects.append([x+r['dotX1'],y+r['dotY1'],r['dotX2']-r['dotX1'],r['dotY2']-r['dotY1']])
        for _,r in items(lib,'POLY'):
            p,q=r['points']
            strokes.append([x+p['x'],y+p['y'],x+q['x'],y+q['y']])
        for pid,p in items(lib,'PIN'):
            num=c.children(lib,pid)['Pin Number']
            xx,yy=x+p['x'],y+p['y']
            dx,dy={0:(1,0),90:(0,-1),180:(-1,0),270:(0,1)}[p['rotation']]
            strokes.append([xx,yy,xx+dx*p['length'],yy+dy*p['length']])
            if ref in ('J1','J2'):
                pins.append([xx+dx*35,yy,num,info['pinMap'][ref+'.'+num]])
        for _,attr in items(sheet,'ATTR'):
            if attr['parentId']==i and attr['valueVisible']:
                labels.append([attr['x'],attr['y'],attr['value'],attr['key']])
    for _,v in items(sheet,'ATTR'):
        if v['key']=='NET':
            labels.append([v['x'],v['y'],v['value'],'NET'])
    return dict(lines=lines,rects=rects,strokes=strokes,labels=labels,pins=pins,
                joints=[list(k) for k,n in points.items() if n>2],hz=metric(doc,'RC')['value'])
