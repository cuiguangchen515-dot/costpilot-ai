"""Deterministic layouts in editor coordinates. Native verification is separate."""
from __future__ import annotations

import json
from copy import deepcopy
from uuid import NAMESPACE_URL, uuid5
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from ...design.quality.schematic_wiring import plan_wiring
from ...stage2_close.ldo import plan as ldo
from ...models.project import EngineeringChange, Project
from ...models.enums import ChangeType
from ...models.schematic import Schematic, Component, Net, Pin

LIB = json.loads(Path(__file__).with_name("library.json").read_text(encoding="utf8"))
BOUNDS = (60, 60, 1090, 700)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def resolve(text):
    """Do not silently replace a different frequency, voltage or requested part."""
    if ''.join(text.lower().split()) in {'555闪烁led', '555led闪烁', 'ne555闪烁led'}:
        return '555'
    for k in ('3V3', '1V8'):
        ref = LIB[k]
        try:
            gen = ldo(text, ref['assumptions'])
        except ValueError:
            continue
        if (all(p['supplier'] == ref['parts'][p['ref']]['supplier'] and
                p['mpn'] == ref['parts'][p['ref']]['mpn'] for p in gen['parts'])
                and {p:n['name'] for n in gen['nets'] for p in n['pins']} == ref['nets']):
            return k
    raise ValueError('需求不在已核对的 LDO 或 555 样例范围内')


def recognize(parts, nets):
    """Identify by inventory and pin graph, never by a name substring."""
    ids = {r:p['supplier'] for r,p in parts.items()}
    for key, ref in LIB.items():
        if ids == {r:p['supplier'] for r,p in ref['parts'].items()} and nets == ref['nets']:
            return key
    raise ValueError('unrecognized inventory or net graph')


def rotate(x,y,angle):
    return {0:(x,y),90:(y,-x),180:(-x,-y),270:(-y,x)}[angle]


def rect(points, pad=0):
    xs,ys=zip(*points)
    return min(xs)-pad,min(ys)-pad,max(xs)+pad,max(ys)+pad


def hits(a,b,touch=True):
    w=min(a[2],b[2])-max(a[0],b[0])
    h=min(a[3],b[3])-max(a[1],b[1])
    return min(w,h)>=0 if touch else min(w,h)>0


def audit(page):
    """Check physical islands first. Combine separate islands only via named ports."""
    segments=[]; graph=defaultdict(lambda:defaultdict(set))
    bodies=page['bodies']
    for r,s in combinations(bodies,2):
        require(not hits(bodies[r],bodies[s]),'overlapping parts')
    for line in page['lines']:
        net=line['net']
        require(len(line['path'])>=2,'short path')
        for a,b in zip(line['path'],line['path'][1:]):
            a,b=tuple(a),tuple(b)
            require((a[0]==b[0]) ^ (a[1]==b[1]),'diagonal or point')
            box=rect([a,b])
            require(all(BOUNDS[0]<=x<=BOUNDS[2] and BOUNDS[1]<=y<=BOUNDS[3] for x,y in (a,b)),'page bounds')
            for l,t,r,u in bodies.values():
                require(not (box[0]<r and box[2]>l and box[1]<u and box[3]>t),'wire through part')
            for other,old in segments:
                require(net==other or not hits(box,old),'foreign contact')
            require(b not in graph[net][a],'repeated segment')
            segments.append((net,box))
            graph[net][a].add(b)
            graph[net][b].add(a)
    for pin,point in page['pins'].items():
        for net,(x,y,u,v) in segments:
            if x<=point[0]<=u and y<=point[1]<=v:
                require(page['nets'][pin]==net,'wrong pin on wire')
    for i,(net,b) in enumerate(segments):
        for other,c in segments[:i]:
            if net!=other:continue
            if b[0]==b[2]==c[0]==c[2]:
                require(min(b[3],c[3])<=max(b[1],c[1]),'overlapping verticals')
            if b[1]==b[3]==c[1]==c[3]:
                require(min(b[2],c[2])<=max(b[0],c[0]),'overlapping horizontals')
    pins={tuple(p):k for k,p in page['pins'].items()}
    require(len(pins)==len(page['nets']) and set(pins.values())==set(page['nets']),'pin set')
    for port in page['ports']:
        require(page['nets'].get(port['pin'])==port['net'],'incorrect port')
        require(port['kind']=={'5V':'Power','GND':'Ground','N_TRIG':'BI'}.get(port['net']),'port type')
    labels={tuple(p['point']):p['net'] for p in page['ports']}
    require(len(labels)==len(page['ports']) and not labels.keys() & pins.keys(),'port overlap')
    require({a['pin'] for a in page['ports']}=={k for k,n in page['nets'].items() if n in ('5V','GND','N_TRIG')},'missing required port')
    require(set(graph)==set(page['nets'].values()),'unexpected net')
    for q,n in labels.items():
        require(q in graph[n],'floating port')
    seen={}
    for n,g in graph.items():
        for vertex in g:
            if vertex in pins:
                seen[pins[vertex]]=n
            require(len(g[vertex])!=1 or vertex in pins or vertex in labels,'hanging wire')
        todo=set(g);groups=[]
        while todo:
            reached=set();stack=[next(iter(todo))]
            while stack:
                v=stack.pop()
                if v not in reached:
                    reached.add(v)
                    stack.extend(g[v]-reached)
            require(bool(reached & pins.keys()),'island without pin')
            groups.append(reached)
            todo-=reached
        if len(groups)>1:
            require(all(any(labels.get(p)==n for p in group) for group in groups),'isolated island')
    require(seen==page['nets'],'pin mismatch')
    return dict(matched=len(seen),segments=len(segments),foreign_contacts=0,body_crossings=0)


def layout(key, compact=True):
    ref=LIB[key]
    nets=ref['nets']
    require(recognize(ref['parts'],nets)==key,'profile')
    poses={'U1':(540,370,0)}
    if key=='555':
        poses.update(R1=(715,210,0),R2=(755,320,0),C1=(900,410,0),
                     C2=(745,510,0),R3=(335,450,0),LED1=(245,545,0))
        if not compact:
            poses={r:(x+(55 if x>540 else -55 if x<540 else 0),y,rot) for r,(x,y,rot) in poses.items()}
    else:
        span=175 if compact else 285
        for r in ('C1','C2'):
            pin,=[i for i in ref['parts'][r]['offsets'] if nets[r+'.'+i]!='GND']
            dx,dy=ref['parts'][r]['offsets'][pin]
            require(dx!=0 and dy==0,'cap orientation')
            poses[r]=(540+(-span if nets[r+'.'+pin]=='VIN' else span),500,90 if dx>0 else 270)
    parts=[];pins={};bodies={}
    for r,(x,y,angle) in poses.items():
        item=ref['parts'][r]
        def xy(v):
            a,b=rotate(*v,angle)
            return x+a,y+b
        pin_map={i:nets[r+'.'+i] for i in item['offsets']}
        ends={r+'.'+i:xy(v) for i,v in item['offsets'].items()}
        pins.update(ends)
        rect0=item['box']
        box=rect([xy(rect0[:2]),xy(rect0[2:])])
        bodies[r]=rect([box[:2],box[2:],*ends.values()])
        parts.append(dict(ref=r,x=x,y=y,rotation=angle,pins=pin_map,body=box,
                          **{k:item[k] for k in ['supplier','mpn','value']}))
    lines=[];ports=[];reserve=[];signals=defaultdict(list)
    for pin,(x,y) in pins.items():
        n=nets[pin];r=pin.split('.')[0]
        if n not in ('GND','5V','N_TRIG'):
            signals[n].append(pin)
            continue
        if key!='555':
            if r!='U1':
                path=[(x,y),(x,y+40)]
            elif x<540:
                path=[(x,y),(x-50,y),(x-50,y+45)]
            else:
                path=[(x,y),(x+110,y),(x+110,y-50)]
        else:
            sign=-1 if x<poses[r][0] else 1
            distance=45 if r=='U1' and n=='N_TRIG' else 25
            path=[(x,y),(x+sign*distance,y)]
            if n!='N_TRIG':
                up = pin=='U1.1' or (n=='5V' and pin!='U1.4')
                path.append((path[-1][0],y+(-35 if up else 35)))
        port=path[-1]
        kind={'5V':'Power','GND':'Ground','N_TRIG':'BI'}[n]
        rotation=180 if (kind=='Ground' and port[1]<y or kind=='Power' and port[1]>y) else 0
        if kind=='BI':
            rotation=180 if port[0]<x else 0
        ports.append(dict(net=n,point=port,kind=kind,rotation=rotation,pin=pin))
        lines.append(dict(net=n,path=path))
        reserve.extend(rect([a,b],5) for a,b in zip(path,path[1:]))
        reserve.append(rect([port],20 if kind!='BI' else 8))
    # Reserve space around the regulator's lower label and ground symbol.
    if key=='3V3':
        reserve.append((485,388,600,455))
    if key=='1V8':
        reserve.append((505,395,586,427))
    result=plan_wiring({'nets':[dict(name=n,pins=ps) for n,ps in signals.items()]},
        {p:pins[p] for v in signals.values() for p in v},list(bodies.values())+reserve,BOUNDS,
        clearance=10,geometry_evidence=ref['source'],body_inventory_complete=True)
    require(result['status']=='PLAN_READY',result.get('reason','routing failed'))
    for route in result['routes']:
        lines.extend(dict(net=route['net'],path=path) for path in route['paths'])
    page=dict(profile=key,parts=parts,pins=pins,nets=nets,bodies=bodies,lines=lines,
              ports=ports,source=ref['source'],junctions=result['junctions'])
    page['checks']=audit(page)
    return page


def compile_book(requests,compact=True,shared_pages=None):
    """Each independent test module receives an isolated sheet and pin namespace."""
    from .sheet import sheet_layout
    from .composition import compose
    from .comparison import compare, parts_list
    from .alternates import screening
    require(1<=len(requests)<=8,'1 to 8 modules required')
    # Identity is scoped to this ordered preview, not to a native project.
    scope=uuid5(NAMESPACE_URL, 'costpilot:s31:'+json.dumps(requests))
    def uid(path):
        return uuid5(scope,path).hex
    project=Project(id=scope.hex,name='CostPilot S3',metadata={'scope':'PREVIEW_ONLY','pins':{},'pages':{}})
    pages=[]
    comparisons=[]
    cache={}
    for idx,text in enumerate(requests):
        key=resolve(text)
        if key not in cache:
            tight,wide=sheet_layout(key),sheet_layout(key,False)
            cache[key]=(tight,wide,compare(tight,wide))
        tight,wide,comparison=deepcopy(cache[key])
        p=tight if compact else wide
        comparisons.append(comparison)
        sheet=Schematic(id=uid(f'{idx}/page'),project_id=project.id,name=f'{idx+1} · {key}',page_index=idx)
        nets={n:Net(id=uid(f'{idx}/net/{n}'),schematic_id=sheet.id,name=n) for n in sorted(set(p['nets'].values()))}
        for item in p['parts']:
            c=Component(id=uid(str(idx)+'/part/'+item['ref']),schematic_id=sheet.id,designator=item['ref'],value=item['value'],
                        supplier_part=item['supplier'],manufacturer_part=item['mpn'],
                        x=item['x'],y=item['y'],rotation=item['rotation'])
            sheet.components.append(c)
            for i,n in item['pins'].items():
                x,y=p['pins'][item['ref']+'.'+i]
                pin=Pin(id=uid(c.id+'/'+i),component_id=c.id,pin_number=i,x=x,y=y,net_id=nets[n].id)
                nets[n].pin_ids.append(pin.id)
                project.metadata['pins'][pin.id]=pin.model_dump(mode='json')
        sheet.nets=list(nets.values())
        project.metadata['pages'][sheet.id]=p
        project.schematics.append(sheet)
        pages.append(p)
    bom=parts_list(pages)
    project.metadata.update(layoutComparison=comparisons,bom=bom,screening=screening(bom))
    data=project.model_dump(mode='json')
    data['metadata']['composition']=compose(data,shared_pages)
    return dict(project=data,pages=pages,compact=compact,requests=requests)


def reflow(requests, previous, shared_pages=None):
    current=compile_book(requests,previous,shared_pages)
    target=compile_book(requests,not previous,shared_pages)
    require(current['project']['metadata']['composition']==target['project']['metadata']['composition'],
            '排版改变了模块连接')
    project=current['project']
    # Preserve component, sheet and pin identities through the proposal.
    new=target['pages']
    for sheet,p in zip(project['schematics'],new):
        project['metadata']['pages'][sheet['id']]=p
        for c,item in zip(sheet['components'],p['parts']):
            require(c['designator']==item['ref'],'identity changed')
            c.update({k:item[k] for k in ['x','y','rotation']})
            for pin in project['metadata']['pins'].values():
                if pin['component_id']==c['id']:
                    pin['x'],pin['y']=p['pins'][item['ref']+'.'+pin['pin_number']]
    change=EngineeringChange(project_id=project['id'],type=ChangeType.OPTIMIZE,
            description='切换原理图间距',before_snapshot=json.dumps(current['pages']),
            after_snapshot=json.dumps(new),rationale='保持网络和引脚不变，重新安排元件与正交线')
    project['changes'].append(change.model_dump(mode='json'))
    return dict(project=Project.model_validate(project).model_dump(mode='json'),pages=new,
                compact=not previous,requests=requests)
