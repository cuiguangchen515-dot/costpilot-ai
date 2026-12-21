"""Merge only overlapping spans of equal layer, net, direction, centreline and width."""
import math, uuid
from collections import defaultdict
from bridge89 import *

UNIT=10000


def linekey(t):
    (x,y),(u,v)=[tuple(round(c*UNIT) for c in point) for point in t['points']]
    dx,dy=u-x,v-y
    check(dx or dy,'ZERO_LENGTH')
    check(dx==0 or dy==0 or abs(dx)==abs(dy),'TRACK_ANGLE')
    m=2 if dx==0 else dy//dx
    offset=x if dx==0 else y-m*x
    a,b=sorted((y,v) if dx==0 else (x,u))
    return (t['layer'],t['net'],t['width'],m,offset),a,b


def group(rows):
    groups=defaultdict(list)
    for i,t in enumerate(rows):
        k,a,b=linekey(t)
        groups[k].append((a,b,i))
    return groups


def coverage(rows):
    out={}
    for key,spans in group(rows).items():
        merged=[]
        for a,b,_ in sorted(spans):
            if merged and a<=merged[-1][1]:
                merged[-1][1]=max(merged[-1][1],b)
            else:
                merged.append([a,b])
        out[key]=merged
    return out


def dedup(rows):
    remove=set()
    add=[]
    diffs=[]
    for key,spans in group(rows).items():
        layer,net,width,m,offset=key
        def point(a):
            x,y=(offset,a) if m==2 else (a,m*a+offset)
            return x/UNIT,y/UNIT
        blocks=[]
        end=None
        for a,b,i in sorted(spans):
            if end is None or a>=end:
                blocks.append([])
            blocks[-1].append((a,b,i))
            end=max(b,end or b)
        for block in blocks:
            if len(block)==1:
                continue
            remove.update(i for a,b,i in block)
            events=Counter()
            for a,b,i in block:
                events[a]+=1
                events[b]-=1
            # Split at every old endpoint, including branch points with no change in depth.
            points=sorted(events)
            count=0
            for a,b in zip(points,points[1:]):
                count+=events[a]
                check(count>0,'GAP')
                t=dict(points=[point(a),point(b)],net=net,layer=layer,width=width)
                add.append(t)
                if count>1:
                    diffs.append(dict(**t,copies=count,excessMm=round(math.dist(*t['points'])*(count-1),7)))
    clean=[t for i,t in enumerate(rows) if i not in remove]+add
    check(coverage(clean)==coverage(rows),'COVERAGE_DRIFT')
    check({p for t in clean for p in t['points']}=={p for t in rows for p in t['points']},'ENDPOINT_DRIFT')
    return clean,diffs,remove,add


def serialize(a):
    return '('+' '.join(serialize(x) for x in a)+')' if isinstance(a,list) else a


def revised(data,d):
    root=parse(data)
    traces=extract(root,d)
    clean,changes,skip,new=dedup(traces)
    if not changes:
        return data,[]
    it=iter(range(len(traces)))
    prefix='' if d['layers']==2 else '/'
    target=[]
    for node in root[1:]:
        if node[0]=='segment' and next(it) in skip:
            continue
        if node[0]=='zone':
            node=[x for x in node if not isinstance(x,list) or x[0]!='filled_polygon']
        target.append(node)
    for t in new:
        layer=['F.Cu','B.Cu','In2.Cu'][t['layer']]
        (x,y),(u,v)=t['points']
        uid=str(uuid.uuid5(uuid.NAMESPACE_URL,'costpilot:89:'+repr(t)))
        h=d['board']['height']
        target.append(['segment',['start',str(x),str(round(h-y,4))],['end',str(u),str(round(h-v,4))],
                       ['width',str(t['width'])],['layer',json.dumps(layer)],['net',json.dumps(prefix+t['net'])],
                       ['uuid',json.dumps(uid)]])
    raw=('(kicad_pcb\n'+'\n'.join(map(serialize,target))+'\n)\n').encode()
    check(counter(extract(parse(raw),d))==counter(clean),'CLEAN_SERIALIZATION')
    return raw,changes


def build(n,root):
    b,files,asset,bindings,d=model(n)
    before=files['CP84_'+n+'.kicad_pcb']
    data,changes=revised(before,d)
    if not changes:
        return dict(case=n,changes=[],before=b['segments'],after=b['segments'])
    check(not revised(data,d)[1],'SECOND_PASS_CHANGED')
    report=convert(n,data,root/n)
    audit=dict(case=n,changes=changes,before=b['segments'],after=report['geometry']['segments'],
               redundantMm=round(sum(t['excessMm'] for t in changes),7),sameCoverage=True,
               oldEndpointsRetained=True,release=False)
    (root/n/'cleanup.json').write_text(json.dumps(audit,indent=2)+'\n')
    return audit


if __name__=='__main__':
    for name in NAMES:
        print(build(name,Path(sys.argv[1])),flush=True)
