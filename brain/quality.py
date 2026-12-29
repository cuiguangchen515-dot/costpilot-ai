"""S9.6 geometry policy for CostPilot's single-sheet native projects. No renderer or DRC emulation."""
from collections import defaultdict
from itertools import combinations
import math
import core_tools as c
from core_tools import items, check

RULESET = 'S9.6-geometry-1'
MIN_SCORE = 85
MM = 0.0254
EPS = 1e-5


def one(rows):
    only, = rows
    return only


def box(x,y,w,h):
    check(w>0 and h>0,'SIZE')
    return (x-w/2,y-h/2,x+w/2,y+h/2)


def bounds(points):
    xs,ys=zip(*points)
    return min(xs),min(ys),max(xs),max(ys)


def rect(path):
    check(len(path)==11 and path[2]=='L','RECTANGULAR_PATH')
    xy=path[:2]+path[3:]
    pts=list(zip(xy[::2],xy[1::2]))
    check(pts[0]==pts[-1] and len(set(pts))==4 and
          all((x==u) != (y==v) for (x,y),(u,v) in zip(pts,pts[1:])),'RECTANGLE')
    return bounds(pts)


def contains(a,b):
    return a[0]<=b[0]+EPS and a[1]<=b[1]+EPS and a[2]+EPS>=b[2] and a[3]+EPS>=b[3]


def overlap(a,b):
    return all(min(a[i+2],b[i+2])-max(a[i],b[i])>EPS for i in (0,1))


def shift(comp,x,y,field='angle'):
    check(comp[field]%90==0,'ORIENTATION')
    for _ in range(int(comp[field]//90)%4):
        x,y=-y,x
    return comp['x']+x,comp['y']+y


def transform(comp,r):
    return bounds([shift(comp,*r[:2]),shift(comp,*r[2:])])


def silk_box(v):
    check(v['origin']=='CENTER_MIDDLE' and not v['mirror'] and not v['reverse'] and
          not v['keyVisible'] and v['angle']%90==0,'SILK_STYLE')
    size=v['fontSize']
    w,h=size*len(v['value'])*.8+v['strokeWidth'],size+v['strokeWidth']
    if v['angle']%180:
        w,h=h,w
    return box(v['x'],v['y'],w,h)


def sheet_box(v):
    check(v['rotation']==0 and v['align'] in ('CENTER_MIDDLE','LEFT_BOTTOM','RIGHT_BOTTOM'),'TEXT_STYLE')
    x,y,h=v['x'],v['y'],v['fontSize']
    check(v['value'].isascii(),'FONT')
    w=h*.62*len(v['value'])
    if v['align']!='CENTER_MIDDLE':
        x+=w/2 if v['align']=='LEFT_BOTTOM' else -w/2
        y-=h/2
    return box(x,y,w,h)


def target_symbols(d,sheet):
    """Network flags use a closed arrow, distinct from plain wire labels."""
    parts=dict(items(sheet,'COMPONENT'))
    for i,v in items(sheet,'ATTR'):
        if v['key']!='Name' or not v['valueVisible']:
            continue
        pid=v['parentId']
        comp=parts[pid]
        fields=c.children(sheet,pid)
        check(not comp['isMirror'] and 'Designator' not in fields,'FLAG_PARENT')
        sym=fields['Symbol']
        poly=one(b for _,b in items(d['SYMBOL',sym],'POLY') if b['closed'])
        pts=poly['points']
        check(len(pts)==7 and pts[0]==pts[-1] and comp['rotation'] in (0,180),'FLAG_SHAPE')
        # Use the rectangular interior, excluding the triangle at the pin.
        r=bounds([shift(comp,pts[k]['x'],pts[k]['y'],'rotation') for k in (1,2,4,5)])
        yield i,v,r,sym,poly,comp


def sheet_checks(d,issues):
    sheet=c.page(d)
    frame=one((i,v) for i,v in items(sheet,'COMPONENT') if v['partId'].startswith('default'))
    sym=c.children(sheet,frame[0])['Symbol']
    frames=sorted(((v['dotX1'],v['dotY1'],v['dotX2'],v['dotY2']) for _,v in items(d['SYMBOL',sym],'RECT')),
                  key=lambda r:(r[2]-r[0])*(r[3]-r[1]),reverse=True)
    check(len(frames)==3 and frame[1]['x']==frame[1]['y']==0,'SHEET_FRAME')
    inner,title=frames[1:]
    refs=set(c.attrs(c.bridge.pcb_of(d)))
    check({v['value'] for _,v in items(sheet,'ATTR') if v['key']=='Designator' and
           v['parentId']!=frame[0] and not str(v['value']).startswith('#PWR')}==refs,'SHEET_REFS')
    labels={}
    owners={i:c.children(sheet,i).get('Designator',i) for i,_ in items(sheet,'COMPONENT')}
    def add(code,key,area,other=''):
        issues.append(dict(kind=code,side='SCH',target=key,other=other,
                           bounds=[round(t,4) for t in area],unit='sheet'))
    def name(i,v):
        return owners.get(v['parentId'],v['parentId'])+'/'+v['key']+' '+v['value']+' #'+i
    # A hidden wire attribute is normal when a separate flag at its endpoint shows the same name.
    import rc_sheet
    if rc_sheet.active(d):
        rc_sheet.audit(d)
        # C3 groups contiguous lines by net. All three group labels must be visible.
        segments={v['lineGroup']:v for _,v in items(sheet,'LINE')}
    else:
        segments=c.unique((v['lineGroup'],v) for _,v in items(sheet,'LINE'))
    wires=c.unique((v['parentId'],v) for _,v in items(sheet,'ATTR') if v['key']=='NET')
    check(set(wires)==set(segments)==set(dict(items(sheet,'WIRE'))) and wires,'WIRE_LABELS')
    endpoint_text=set()
    for pid,part in items(sheet,'COMPONENT'):
        if pid==frame[0]:
            continue
        if not str(owners[pid]).startswith('#PWR') and owners[pid]!=pid:
            continue
        for _,attr in items(sheet,'ATTR'):
            if attr['parentId']==pid and attr['key'] in ('Name','Value') and attr['valueVisible']:
                endpoint_text.add((round(part['x'],4),round(part['y'],4),attr['value']))
    for wid,w in wires.items():
        seg=segments[wid]
        ends={(round(seg[k+'X'],4),round(seg[k+'Y'],4),w['value']) for k in ('start','end')}
        if not w['value'] or (not w['valueVisible'] and not endpoint_text.intersection(ends)):
            add('SCH_HIDDEN',wid,(seg['endX'],seg['endY'])*2)
    for i,v in items(sheet,'ATTR'):
        if v['parentId']==frame[0]:
            continue
        if v['key']=='Designator' and not str(v['value']).startswith('#PWR') and (not v['valueVisible'] or not v['value']):
            add('SCH_HIDDEN',i,(0,0,0,0))
        if v['valueVisible'] and v.get('value'):
            labels[name(i,v)]=sheet_box(v)
    for i,v in items(sheet,'TEXT'):
        labels[i+' '+v['value']]=sheet_box(v)
    for key,r in labels.items():
        if not contains(inner,r) or overlap(r,title):
            add('SHEET_EDGE',key,r)
    for (a,r),(b,t) in combinations(labels.items(),2):
        if overlap(r,t):
            add('TEXT_OVERLAP',a,r,b)
    for i,v,area,*_ in target_symbols(d,sheet):
        if not contains(area,labels[name(i,v)]):
            add('FLAG_OVERFLOW',name(i,v),labels[name(i,v)])
    return len(labels)


def board_checks(d,issues):
    p=c.bridge.pcb_of(d)
    parts=c.attrs(p)
    pins=c.pin_map(p)
    check(parts and pins and len(items(p,'COMPONENT'))==len(parts),'PARTS')
    check(len(items(p,'POLY'))==1 and not any(items(p,t) for t in ('ARC','STRING','TEXT','REGION')),'PCB_GRAPHICS')
    board=rect(one(v['path'] for _,v in items(p,'POLY') if v['polyType']=='BOARD_OUTLINE'))
    check(len(pins)==len(items(p,'PAD_NET')),'PIN_COUNT')
    labels,positions,obstacles,netpoints={}, {}, [],defaultdict(list)
    def add(code,key,r,other=''):
        issues.append(dict(kind=code,side='PCB',target=key,other=other,unit='mm',
                           bounds=[round(x*MM,4) for x in (r[0],-r[3],r[2],-r[1])]))
    check(not any(v.get('valueVisible') and v['key']!='Designator' for _,v in items(p,'ATTR')),'OTHER_SILK')
    for key,(comp,a) in sorted(parts.items()):
        check(comp['layerId']==1,'SIDE')
        positions[key]=comp['x'],comp['y']
        lib=d['FOOTPRINT',a['Footprint']]
        body=rect(one(v['path'] for _,v in items(lib,'POLY') if v['layerId']==9))
        obstacles.append(('SILK_BODY',key,transform(comp,body)))
        for _,v in items(lib,'PAD'):
            check(v['layerId']==1 and v['defaultPad']['padType']=='RECT' and v['padAngle']==0,'PAD_STYLE')
            pin=key+'.'+v['num']
            x,y=v['centerX'],v['centerY']
            netpoints[pins[pin]].append(shift(comp,x,y))
            r=box(x,y,v['defaultPad']['width'],v['defaultPad']['height'])
            obstacles.append(('SILK_PAD',pin,transform(comp,r)))
    check(sum(map(len,netpoints.values()))==len(pins),'PADS')
    for i,v in items(p,'VIA'):
        obstacles.append(('SILK_VIA',i,box(v['centerX'],v['centerY'],v['viaDiameter'],v['viaDiameter'])))
    for _,v in items(p,'ATTR'):
        if v['key']!='Designator':
            continue
        key=v['value']
        check(key in parts and key not in labels,'DESIGNATOR')
        if not v['valueVisible'] or v['layerId']!=3:
            add('SILK_HIDDEN',key,(*positions[key],*positions[key]))
            continue
        r=labels[key]=silk_box(v)
        if not contains(board,r):
            add('BOARD_EDGE',key,r)
        for code,other,t in obstacles:
            if overlap(r,t):
                add(code,key,r,other)
    check(len([v for _,v in items(p,'ATTR') if v['key']=='Designator'])==len(parts),'DESIGNATOR_COUNT')
    for (key,r),(other,t) in combinations(labels.items(),2):
        if overlap(r,t):
            add('SILK_OVERLAP',key,r,other)
    aligned=set()
    for (a,(x,y)),(b,(u,v)) in combinations(positions.items(),2):
        if min(abs(x-u),abs(y-v))*MM<=.25+EPS:
            aligned.update([a,b])
    length=signal=0
    offgrid=0
    layers=defaultdict(float)
    lines=items(p,'LINE')
    check(lines,'NO_TRACES')
    for i,v in lines:
        dx,dy=abs(v['startX']-v['endX']),abs(v['startY']-v['endY'])
        dist=math.hypot(dx,dy)*MM
        check(dist>0 and v['netName'] in netpoints,'LINE')
        length+=dist
        layers[str(v['layerId'])]+=dist
        if v['netName']!='GND':
            signal+=dist
        if min(dx,dy,abs(dx-dy))*MM>.001:
            offgrid+=1
            add('TRACE_ANGLE',i,bounds([(v['startX'],v['startY']),(v['endX'],v['endY'])]),v['netName'])
    spans=[bounds(pts) for n,pts in netpoints.items() if n!='GND' and len(pts)>1]
    hpwl=sum((u-x+v-y)*MM for x,y,u,v in spans)
    check(hpwl>0 and signal>0,'SPAN')
    vias=items(p,'VIA')
    return dict(parts=len(parts),silks=len(labels),aligned=len(aligned),
                alignedPercent=round(100*len(aligned)/len(parts),1),tracks=len(lines),
                lengthMm=round(length,3),byLayerMm={k:round(a,3) for k,a in sorted(layers.items())},
                nonGroundMm=round(signal,3),hpwlMm=round(hpwl,3),lengthRatio=round(signal/hpwl,3),
                vias=len(vias),signalVias=sum(v['netName']!='GND' for _,v in vias),
                signalPads=sum(len(v) for k,v in netpoints.items() if k!='GND'),offAxis=offgrid)


def evaluate(doc):
    issues=[]
    m=board_checks(doc,issues)
    m['texts']=sheet_checks(doc,issues)
    issues.sort(key=lambda v:(v['kind'],v['target'],v['other']))
    pcb={i['target'] for i in issues if i['side']=='PCB' and i['kind']!='TRACE_ANGLE'}
    sch={i['target'] for i in issues if i['side']=='SCH'}
    def clamp(x,limit):
        return round(max(0,min(limit,x)),1)
    points=dict(silk=clamp(35-10*len(pcb),35),sheet=clamp(25-8*len(sch),25),
                alignment=clamp(15*m['aligned']/m['parts'],15),
                routing=clamp(15-12*max(0,m['lengthRatio']-1)-2*m['offAxis'],15),
                vias=clamp(10-10*m['signalVias']/max(m['signalPads'],1),10))
    score=round(sum(points.values()),1)
    ok=not pcb and not sch and score>=MIN_SCORE
    return dict(rules=RULESET,threshold=MIN_SCORE,score=score,points=points,metrics=m,
                issues=issues,decision='GEOMETRY_OK' if ok else 'BLOCKED',
                gate='PENDING_NATIVE_DRC' if ok else 'BLOCKED',release=False)


def assess(path):
    import zipfile
    try:
        doc=c.docs(path)
        check(sum(k=='SCH_PAGE' for k,_ in doc)==sum(k=='PCB' for k,_ in doc)==1,'ONE_BOARD')
        data=evaluate(doc)
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,AttributeError,StopIteration,zipfile.BadZipFile):
        data=dict(rules=RULESET,threshold=MIN_SCORE,decision='UNKNOWN',gate='BLOCKED',
                  score=None,issues=[],release=False)
    return dict(data,sha256=c.bridge.sha(path))


def acceptance(report,facts,identity):
    """Only called after native project and netlist checks. Facts are operator observations."""
    if (report.get('decision')!='GEOMETRY_OK' or report.get('rules')!=RULESET or
        report.get('threshold')!=MIN_SCORE or report.get('score',0)<MIN_SCORE or
        report.get('release') is not False or any(x['kind']!='TRACE_ANGLE' for x in report['issues'])):
        return 'BLOCKED_GEOMETRY'
    if report.get('sha256')!=identity.get('sha256') or not isinstance(facts,dict) or any(facts.get(k)!=v for k,v in identity.items()):
        return 'BLOCKED_IDENTITY'
    for field in ('saved','closedBoth','reopened','textClear','silkClear','noManualEdits'):
        if facts.get(field) is not True:
            return 'BLOCKED_'+field
    for field in ('first','second'):
        row=facts.get(field)
        expected={'items':126,'errors':0,'ratsnest':0}
        if type(row)!=dict or row!=expected or any(type(x)!=int for x in row.values()):
            return 'BLOCKED_'+field
    return 'RECORDS_MATCH_PENDING_VISUAL_REVIEW'
