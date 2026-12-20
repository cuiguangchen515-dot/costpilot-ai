"""Bounded native EPRO2 export checks. No web access. A file match never asserts native DRC."""
import sys,json,math,hashlib,zipfile
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage85'))
from gate import read,sha,check,docs,items,pcb_of,attrs,unique,expected,page,parts,fingerprint,bom,inspect_pair
from bridge import net_profile,check_symbols,delta
from native import compare
from web84 import rail_map
NAMES=('LDO2','NODE4','NODE6')
def layers(n):
    return [1]+list(range(15,15+n-2))+[2]
def planes(n):
    return {2:{1:'GND',2:'GND'},4:{1:'GND',2:'GND',15:'GND',16:'VCC'},
            6:{1:'GND',2:'GND',15:'GND',17:'VCC',18:'GND'}}[n]
def refs(pcb):
    return unique((q['parentId'],q['value']) for _,q in items(pcb,'ATTR') if q['key']=='Designator')
def dimensions(q):
    return tuple(round(v,4) for v in q)
def geometry(doc,d,bindings,*,filled):
    b=d['board'];n=d['layers'];h=b['height'];w=b['width']
    p=pcb_of(doc);table=attrs(p);ref=refs(p)
    check(set(table)==set(bindings)==set(d['placement']),'REF_SET')
    want=expected(b);nets=set(want.values())
    check(unique((json.loads(i)[1],True) for i,_ in items(p,'NET'))==dict.fromkeys(nets,True),'NET_SET')
    active=unique((json.loads(i)[1],q) for i,q in items(p,'LAYER') if q['use'] and q['layerType'] in ('SIGNAL','POWER','TOP','BOTTOM','PLANE'))
    order=unique((json.loads(i)[1],q['zIndex']) for i,q in items(p,'LAYER_PHYS'))
    ids=layers(n)
    check(sorted(active,key=order.get)==ids and len({order[i] for i in ids})==n,'STACK')
    check([active[i]['layerName'] for i in ids[1:-1]]==['In%d.Cu'%i for i in range(1,n-1)],'INNER_ORDER')
    def xy(x,y):return dimensions((x*.0254,h+y*.0254))
    def segment(name,layer,width,u,v):return name,layer,round(width,4),tuple(sorted((u,v)))
    traces=Counter(segment(t['net'],[1,2,16][t['layer']],t['width'],dimensions(u),dimensions(v))
                   for t in d['traces'] for u,v in zip(t['points'],t['points'][1:]))
    actual=Counter(segment(q['netName'],q['layerId'],q['width']*.0254,xy(q['startX'],q['startY']),
                           xy(q['endX'],q['endY'])) for _,q in items(p,'LINE'))
    check(traces==actual,'TRACES')
    holes=Counter((q['netName'],xy(q['centerX'],q['centerY']),dimensions((q['holeDiameter']*.0254,q['viaDiameter']*.0254)),
                   q['viaType'],q['layerId']) for _,q in items(p,'VIA'))
    check(holes==Counter((q['net'],dimensions(q['at']),(.52,.86),'NORMAL',12) for q in d['vias']),'VIAS')
    def rectangle(path,gap):
        check(len(path)==11 and path[2]=='L','PATH')
        pts=path[:2]+path[3:]
        check([xy(x,y) for x,y in zip(pts[::2],pts[1::2])]==[(gap,h-gap),(w-gap,h-gap),(w-gap,gap),(gap,gap),(gap,h-gap)],'BOUNDS')
    (_,outline),=items(p,'POLY')
    check(outline['layerId']==11 and outline['polyType']=='BOARD_OUTLINE','OUTLINE')
    rectangle(outline['path'],0)
    pours=unique(items(p,'POUR'))
    check(unique((q['layerId'],q['netName']) for q in pours.values())==planes(n),'PLANE_NET')
    for q in pours.values():
        check(not q['keepIsland'] and len(q['path'])==1 and q['pourType']['pourType']=='SOLID','POUR_RULE')
        rectangle(q['path'][0],.5)
    fills=unique((json.loads(i)[1],q.get('pourFill')) for i,q in items(p,'POURED'))
    if filled is True:
        check(set(fills)==set(pours) and all(fills.values()),'FILL')
        for regions in fills.values():
            check(any(q.get('fill') is True and any(isinstance(path,list) and len(path)>=7
                      and all(type(c) in (int,float) and math.isfinite(c) for c in path[:2])
                      for path in q.get('path',[])) for q in regions),'FILL_PATH')
    if filled is False:check(not fills,'STALE_FILL')
    labels=unique((q['value'],q) for _,q in items(p,'ATTR') if q['key']=='Designator')
    for r,(c,t) in table.items():
        a=bindings[r];pos=d['placement'][r];label=labels[r]
        check(xy(c['x'],c['y'])==dimensions((pos['x'],pos['y'])) and c['angle']%360==pos['angle']%360 and c['layerId']==1,'POSE '+r)
        check(label['layerId']==3 and label['valueVisible'] and xy(label['x'],label['y'])==dimensions(d['labels'][r]),'SILK '+r)
        check(c['attrs']['Unique ID']==a['Unique ID'] and c['attrs'].get('Channel ID')==a['Channel ID'] and
              'Channel ID' not in t and 'Datasheet' not in t,'CHANNEL '+r)
        check(all(t.get(k)==a[k] for k in ('Device','Footprint','Name','Supplier','Nominal')),'PART '+r)
        check(('SYMBOL',a['Symbol']) in doc and ('DEVICE',a['Device']) in doc,'SYMBOL '+r)
    for field in ('Channel ID','Unique ID'):
        check(len(set(a[field] for a in bindings.values() if a[field]))==len(bindings),'DUPLICATE '+field)
    pads={}
    for r,(c,t) in table.items():
        nums=[q['num'] for _,q in items(doc['FOOTPRINT',t['Footprint']],'PAD')]
        check(Counter(nums)==Counter(k.split('.')[1] for k in want if k.startswith(r+'.')),'FP_NUMBERS '+r)
    for i,q in items(p,'PAD_NET'):
        kind,part,num,key=json.loads(i)
        r=ref[part];k=r+'.'+num;c,t=table[r]
        check(kind=='PAD_NET' and k not in pads and q['padNet']==want[k],'PAD '+k)
        pad=unique(items(doc['FOOTPRINT',t['Footprint']],'PAD'))[key]
        check(pad['num']==num and pad['layerId']==1 and pad['hole']['width']==pad['hole']['height']==0,'PAD_ID '+k)
        a=math.radians(c['angle']);x=pad['centerX'];y=pad['centerY']
        check(xy(c['x']+x*math.cos(a)-y*math.sin(a),c['y']+x*math.sin(a)+y*math.cos(a))==dimensions(d['pads'][k]['center']),'PAD_XY '+k)
        shape=pad['defaultPad'];rect=d['pads'][k]['rect'];angle=(pad['padAngle']+c['angle'])%180
        check(shape['padType']=='RECT' and angle in (0,90),'PAD_SHAPE '+k)
        dims=dimensions((shape['width']*.0254,shape['height']*.0254))
        check((dims if angle==0 else dims[::-1])==dimensions((rect['x2']-rect['x1'],rect['y2']-rect['y1'])),'PAD_SIZE '+k)
        pads[k]=q['padNet']
    check(pads==want,'PADS')
    check(not any(v['title'].startswith('g_') for (kind,_),rows in doc.items() if kind=='SYMBOL' for _,v in items(rows,'META')),'GLOBAL_MARKER')
    if n>2:check(Counter(q['value'] for _,q in items(page(doc),'ATTR') if q['key']=='NET')==Counter(want.values()),'SHEET_NETS')
    return dict(parts=len(table),pins=len(pads),nets=len(nets),segments=sum(traces.values()),vias=sum(holes.values()),
        innerSegments=sum(q['layerId']==16 for _,q in items(p,'LINE')),layers=n,planes=len(pours),fills=len(fills))
def title(p):
    with zipfile.ZipFile(p) as z:return json.loads(z.read('project2.json'))['title']
def verify(base,name):
    row=read(base/'registry.json')['cases'][name]
    pro=base/'projects'/('CP86_'+name+'.epro2');folder=base/'proof'/name
    check(sha(pro)==row['sha256'] and title(pro)=='CP86_'+name,'PROJECT')
    check(sha(folder/'routes.json')==row['routesSHA'],'PLAN')
    doc=docs(pro);report=geometry(doc,read(folder/'routes.json'),row['bindings'],filled=False)
    check(report==row['counts'],'COUNT')
    return report
if __name__=='__main__':
    for n in NAMES:print(n,verify(Path(sys.argv[1]),n))
    print('NATIVE_FILES_MATCH, repour required, nativeDRC=NOT_RUN, release=false')
