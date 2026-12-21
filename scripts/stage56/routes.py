"""Refine S4 guide paths into millimetre-accurate copper on the three audited boards."""
from pathlib import Path
from math import hypot,dist
import sys,json,itertools
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))
from app.manufacturing.routing import _seg_rect_distance as sr,_seg_seg_distance as ss,_point_seg_distance as ps

def need(value,label):
    if not value:raise ValueError(label)
def point(x,y):return (round(x,6),round(y,6))
def sub(a,b):return point(a[0]-b[0],a[1]-b[1])
def rect(x,y,w,h):
    return dict(x1=x-w/2,x2=x+w/2,y1=y-h/2,y2=y+h/2)
def pads(b,l):
    result={}
    for part in b['parts']:
        ref=part['ref'];t=l[ref]
        for p in part['pads']:
            dx,dy=p['x'],p['y'];w,h=p['w'],p['h']
            for _ in range(t['angle']//90):dx,dy,w,h=-dy,dx,h,w
            x,y=point(t['x']+dx,t['y']+dy)
            result[ref+'.'+p['id']]=dict(center=(x,y),net=p['net'],rect=rect(x,y,w,h))
    return result

def direction(a,b):
    x,y=sub(b,a)
    need(x or y,'ZERO_LENGTH')
    need(x==0 or y==0 or abs(x)==abs(y),'ANGLE')
    return ((x>0)-(x<0),(y>0)-(y<0))
def compact(points):
    out=[]
    for p in points:
        if out and p==out[-1]:continue
        if len(out)>1 and direction(out[-2],out[-1])==direction(out[-1],p):out.pop()
        out.append(p)
    return out
def bevel(points):
    path=compact(points);out=[path[0]]
    for a,p,b in zip(path,path[1:],path[2:]):
        x,y=direction(a,p);u,v=direction(p,b);dot=x*u+y*v
        if dot<0:return []
        if dot==0:
            step=min(.2,max(map(abs,sub(a,p)))*.4,max(map(abs,sub(b,p)))*.4)
            out.extend([point(p[0]-step*x,p[1]-step*y),point(p[0]+step*u,p[1]+step*v)])
        else:out.append(p)
    out.append(path[-1])
    return compact(out)
def join(a,b):
    x,y=sub(b,a);d=min(abs(x),abs(y))
    if d==0 or abs(x)==abs(y):return [[a,b]]
    u=d if x>0 else -d;v=d if y>0 else -d
    return [[a,point(a[0]+u,a[1]+v),b],[a,point(b[0]-u,b[1]-v),b]]
def options(a,b,guide):
    yield from join(a,b)
    dx,dy=sub(b,a)
    for d in (.25,-.25):
        if 0<abs(dy)<.1 and abs(dx)>1:
            sign=1 if dx>0 else -1
            yield [a,point(a[0]+.25*sign,a[1]+d),point(b[0]-abs(d-dy)*sign,a[1]+d),b]
        if 0<abs(dx)<.1 and abs(dy)>1:
            sign=1 if dy>0 else -1
            yield [a,point(a[0]+d,a[1]+.25*sign),point(a[0]+d,b[1]-abs(d-dx)*sign),b]
    path=compact(guide)
    for i in range(1,min(4,len(path)-1)):
        for j in range(max(i,len(path)-4),len(path)-1):
            for start,end in itertools.product(join(a,path[i]),join(path[j],b)):
                yield start[:-1]+path[i:j+1]+end[1:]
    # Additional exits at a distance from the quantized pad centre.
    for i in range(1,min(6,len(guide)//2)):
        for start,end in itertools.product(join(a,guide[i]),join(guide[-i-1],b)):
            yield start[:-1]+guide[i:-i]+end
def segments(points):return [(*a,*b) for a,b in zip(points,points[1:])]
def quality(q):
    return length(q)+len(q)*.22+sum(2 for a,b in zip(q,q[1:]) if dist(a,b)<.1)
def length(pts):return sum(dist(a,b) for a,b in zip(pts,pts[1:]))
def clear(seg,net,width,layer,placed,pins,b):
    gap=.20
    if min(*seg,b['width']-max(seg[::2]),b['height']-max(seg[1::2]))<.3+width/2:return False
    if not layer and any(sr(seg,p['rect'])<width/2+gap-1e-7 for p in pins.values() if p['net']!=net):return False
    if any(sr(seg,rect(q['x'],q['y'],q['w'],q['h']))<width/2+gap for q in b['keepouts']):return False
    return all(ss(seg,s)>=(width+w)/2+gap-1e-7 for other,w,z,s in placed if other!=net and z==layer)
def route(r):
    need(r['status']=='TRIAL_READY' and r['stable'],'S4_NOT_STABLE')
    h=r['handoff'];b=h['input'];l=h['placement'];pp=pads(b,l)
    win=next(x for x in [r['original']]+r['runs'] if x['seed']==r['winner'])
    need(l==win['layout'] and not win['issues'] and win['complete'],'INVALID_WINNER')
    placed=[];traces=[];vias=[]
    for ix,path in enumerate(win['trial']['paths']):
        reserved=[]
        for later in win['trial']['paths'][ix+1:]:
            for layer,group in itertools.groupby(later['points'],lambda q:q[2]):
                reserved.extend((later['net'],.25,layer,s) for s in segments(compact([tuple(v[:2]) for v in group])))
        a=pp[path['from']];c=pp[path['to']];net=path['net']
        need(a['net']==c['net']==net,'NET_MISMATCH')
        width=.635 if b['name']!='555' else (.25 if net in ('5V','GND') else .20)
        if b.get('source')=='S7_NEW':width=.25 if net in ('VCC','GND','5V','VIN','VOUT') else .20
        runs=[list(q) for _,q in itertools.groupby(path['points'],lambda p:p[2])]
        need(runs[0][0][2]==runs[-1][-1][2]==0,'SMD_LAYER')
        for i,row in enumerate(runs):
            start=a['center'] if not i else tuple(row[0][:2])
            end=c['center'] if i==len(runs)-1 else tuple(row[-1][:2])
            z=row[0][2]
            if i:
                need(tuple(runs[i-1][-1][:2])==start,'VIA_SHIFT')
                if not any(v['net']==net and v['at']==start for v in vias):
                    vias.append(dict(at=start,net=net))
            paths=[]
            for pts in options(start,end,[tuple(x[:2]) for x in row]):
                v=bevel(pts)
                if len(v)>1:paths.append(v)
            for obstacles in (placed+reserved,placed):
                best=next((pts for pts in sorted(paths,key=quality)
                        if all(clear(seg,net,width,z,obstacles,pp,b) for seg in segments(pts))),None)
                if best:break
            if not best:
                for dx,dy in [(.25,0),(-.25,0),(0,.25),(0,-.25),(.25,.25),(-.25,-.25),(-.25,.25),(.25,-.25)]:
                    shifted=[point(x+dx,y+dy) for x,y,_ in row]
                    for pts in options(start,end,shifted):
                        v=bevel(pts)
                        if len(v)>1 and all(clear(seg,net,width,z,placed,pp,b) for seg in segments(v)):paths.append(v)
                best=next((pts for pts in sorted(paths,key=quality)
                    if all(clear(seg,net,width,z,placed,pp,b) for seg in segments(pts))),None)
            need(best,'ROUTE_BLOCKED '+net+' '+path['from']+' '+path['to'])
            placed.extend((net,width,z,s) for s in segments(best))
            traces.append(dict(net=net,width=width,layer=z,points=best,pair=[path['from'],path['to']],length=round(length(best),6)))
    # GND stitching at clear corners, plus a direct escape on the four-layer supply plane.
    for x,y in [(1.5,1.5),(1.5,b['height']-1.5),(b['width']-1.5,1.5),(b['width']-1.5,b['height']-1.5)]:
        at=point(x,y)
        if any(sr((*at,*at),p['rect'])<.65 for p in pp.values()):continue
        if any(ps(x,y,*s)<.65+w/2 for _,w,_,s in placed):continue
        if any(sr((*at,*at),rect(q['x'],q['y'],q['w'],q['h']))<.65 for q in b['keepouts']):continue
        vias.append(dict(at=at,net='GND'))
    s7=b.get('source')=='S7_NEW'
    outer,hole=(.86,.52) if s7 else (.60,.30)
    gap=outer/2+.20
    if s7:
        for v in vias:
            p=v['at']
            def valid(q):
                if min(*q,b['width']-q[0],b['height']-q[1])<outer/2+.30:return False
                if any(sr((*q,*q),pad['rect'])<gap-1e-7 for pad in pp.values()):return False
                if any(dist(q,u['at'])<outer+.2 for u in vias if u is not v):return False
                return not any(ps(*q,*s)<gap+t['width']/2-1e-7 for t in traces if t['net']!=v['net'] for s in segments(t['points']))
            if valid(p):continue
            # Shift only a layer change, rebuilding every incident path together.
            attached=[t for t in traces if t['net']==v['net'] and p in (t['points'][0],t['points'][-1])]
            need(attached,'STITCH_GAP')
            candidates=[]
            for dx,dy in itertools.product([0,.125,-.125,.25,-.25,.5,-.5],repeat=2):
                q=point(p[0]+dx,p[1]+dy)
                if not valid(q):continue
                update=[]
                for t in attached:
                    guide=t['points']
                    a,z=(q if x==p else x for x in (guide[0],guide[-1]))
                    opts=[bevel(row) for row in join(a,z)]
                    legal=[row for row in opts if len(row)>1 and all(clear(s,t['net'],t['width'],t['layer'],placed,pp,b) for s in segments(row)) and
                           all(ps(*u['at'],*seg)>=gap+t['width']/2-1e-7 for seg in segments(row) for u in vias if u['net']!=t['net'])]
                    if not legal:break
                    update.append(min(legal,key=quality))
                if len(update)==len(attached):candidates.append((dist(p,q),sum(map(quality,update)),q,update))
            need(candidates,'NO_SAFE_VIA_POSITION')
            _,_,v['at'],update=min(candidates)
            for t,line in zip(attached,update):
                t.update(points=line,length=round(length(line),6))
            placed=[(t['net'],t['width'],t['layer'],s) for t in traces for s in segments(t['points'])]
    for i,v in enumerate(vias):
        p=v['at']
        need(min(p[0],p[1],b['width']-p[0],b['height']-p[1])>=outer/2+.30,'VIA_EDGE')
        need(all(sr((*p,*p),q['rect'])>=gap-1e-7 for q in pp.values()),'VIA_ON_PAD')
        need(all(dist(p,q['at'])>=outer+.2-1e-7 for q in vias[:i]),'VIA_COLLISION')
        need(all(ps(*p,*s)>=gap+w/2-1e-7 for n,w,_,s in placed if n!=v['net']),'VIA_GAP')
    return dict(version='S5.1',name=b['name'],board=b,placement=l,pads=pp,traces=traces,vias=vias,viaSize=outer,hole=hole,
                copperLength=round(sum(t['length'] for t in traces),6),layers=2,nativeDRC='NOT_RUN',release=False)
if __name__=='__main__':
    for f in sys.argv[1:]:
        d=route(json.loads(Path(f).read_bytes()))
        print(d['name'],d['copperLength'],len(d['vias']),[e['points'] for e in d['traces']])
