"""Bounded two-layer routing in mm. The board origin is the top left, +y down."""
from heapq import heappush, heappop
from math import hypot, ceil, floor
from collections import defaultdict
from functools import lru_cache
from intake_files import need
from sheet_packages import pattern

W,H=50,40
ANT=(16,0,37,7.05)
# Each functional block has a preferred location. Orientations and placements are
# selected by local search with mechanical bounds and rectilinear net length.
ANCHORS={
 'J1':(6,20,270),'R7':(8.6,17.8,0),'R8':(8.6,22,0),
 'F1':(6.8,27,0),'D1':(7,31,180),'U2':(14,29.2,0),
 'C1':(11.8,25.6,0),'L1':(20,29.5,0),'C2':(24.5,29.4,0),
 'R3':(18.6,33,180),'R4':(14.5,33,180),
 'U1':(26.6,13.6,0),'C3':(14.6,8.5,180),'C4':(14.6,10.9,180),
 'R5':(14.6,13.2,180),'C5':(14.6,15.6,180),'R6':(39.8,21.7,0),
 'SW1':(21,37,0),'SW2':(30,37,0),'J2':(44.5,10,0),
 'R1':(10,8.8,0),'R2':(10,11.3,0),'U3':(4.2,5.9,0),'C6':(4.2,8.6,0),
 'J3':(10.4,2.4,0),'R11':(27,28.7,0),'R12':(27.8,31.4,0),
 'Q1':(33,29.6,0),'BZ1':(43,32.5,0),'D3':(44.7,23.8,0),
}
FIXED={'U1','U3','J1','J2','J3','SW1','SW2','BZ1','U2'}
POWER={'VIN','VBUS','FUSED','LX','V33','GND'}
def thickness(n):return .26 if n in POWER else .18

def transform(x,y,angle,u,v,w,h):
    for _ in range(angle//90):
        u,v,w,h=-v,u,h,w
    return round(x+u,5),round(y-v,5),w,h

def padset(a,pos):
    mapping={p['num']:p['net'] for p in a['pins']}
    out=[]
    for n,u,v,w,h,*drill in pattern(a)[1]:
        x,y,w,h=transform(*pos,u,v,w,h)
        out.append(dict(ref=a['ref'],num=str(n),net=mapping[str(n)],x=x,y=y,w=w,h=h,through=bool(drill)))
    return out

def rect(a):
    return a['x']-a['w']/2,a['y']-a['h']/2,a['x']+a['w']/2,a['y']+a['h']/2

def apart(a,b):
    return max(b[0]-a[2],a[0]-b[2],b[1]-a[3],a[1]-b[3])

def bounds(ref,pos,pads):
    x,y,angle=pos
    if ref=='J1':return (0,y-4.95,6.9,y+4.95)
    w,h={'U1':(19.1,26.6),'U3':(3.1,3.1),'BZ1':(12.3,12.3),
         'SW1':(5.5,3.5),'SW2':(5.5,3.5),'L1':(4.8,4.3),
         'Q1':(3.8,3.1),'J2':(7.7,2.55),'J3':(10.25,2.55)}.get(ref,(0,0))
    boxes=[rect(p) for p in pads]+[(x-w/2,y-h/2,x+w/2,y+h/2)]
    return tuple((min if j<2 else max)(r[j] for r in boxes) for j in range(4))

def place(parts):
    refs={p['ref']:p for p in parts}
    missing=set(refs)-set(ANCHORS)
    need(not missing,'尚无约束位置的位号 · '+', '.join(sorted(missing)))
    required={'J1','J2','J3','U1','U2','U3','R1','R2'}
    need(required<=set(refs) and refs['J1']['value']=='USB4125' and refs['U3']['value']=='AHT20'
         and refs['U1']['value']=='ESP32-S3-WROOM-1' and refs['J3']['value']=='OLED I2C'
         and refs['R1']['pins'][1]['net']=='SDA' and refs['R2']['pins'][1]['net']=='SCL',
         '暂仅支持温室板位号与主控、AHT20、OLED、USB-C 组合。')
    pos={r:ANCHORS[r] for r in refs}
    if refs['U2']['value']=='SY8089AAC':pos['U2']=(14,29.2,180)
    lands={r:padset(refs[r],p) for r,p in pos.items()}
    boxes={r:bounds(r,p,lands[r]) for r,p in pos.items()}
    def free(ref,box):
        return (box[0]>=(-.01 if ref=='J1' else .2) and box[1]>=.2 and box[2]<=49.8 and box[3]<=39.8
                and (ref=='U1' or apart(box,ANT)>.2)
                and all(apart(box,b)>=.32 for r,b in boxes.items() if r!=ref))
    for _ in range(2):
        for ref in sorted(set(refs)-FIXED):
            groups=defaultdict(list)
            for other,pads in lands.items():
                if other!=ref:
                    for p in pads:groups[p['net']].append(p)
            x,y,rot=ANCHORS[ref]
            best=None
            for dx,dy in [(0,0),(-.6,0),(.6,0),(0,-.6),(0,.6),(-1,0),(1,0)]:
                for turn in (0,180,90,270):
                    xyz=(x+dx,y+dy,(rot+turn)%360)
                    ps=padset(refs[ref],xyz)
                    box=bounds(ref,xyz,ps)
                    if not free(ref,box):continue
                    score=(abs(dx)+abs(dy))*.45+(.1 if turn else 0)
                    for p in ps:
                        near=min((abs(p['x']-q['x'])+abs(p['y']-q['y']) for q in groups[p['net']]),default=0)
                        score+=near*(.25 if p['net']=='GND' else 1)
                    if not best or score<best[0]:best=score,xyz,ps,box
            need(best,'无法给 '+ref+' 安排无重叠位置。')
            _,pos[ref],lands[ref],boxes[ref]=best
    result=[]
    for ref,(x,y,angle) in pos.items():
        need(free(ref,boxes[ref]),'器件禁布区或边界冲突 · '+ref)
        result.append(dict(ref=ref,value=refs[ref]['value'],package=refs[ref]['package'],x=x,y=y,
                           angle=angle,box=[round(t,4) for t in boxes[ref]]))
    return result,[p for ps in lands.values() for p in ps]

# 8 cells/mm. Rings include rounding allowance for diagonal segments.
S=8
NX=W*S+1
NY=H*S+1
L=NX*NY
VIA=.84
DRILL=.52
MARGIN=.18

def point(i):return (i%NX/S,(i%L//NX)/S,i//L+1)
def index(p):return round(p['y']*S)*NX+round(p['x']*S)

@lru_cache(None)
def ring(radius,stride=NX):
    k=ceil(radius*S)
    return [j*stride+i for i in range(-k,k+1) for j in range(-k,k+1) if hypot(i,j)<=radius*S]

def stamp(grid,i,net):
    if 0<=i<len(grid) and grid[i]!=net:
        grid[i]=net if grid[i]==0 else -1

def route(pads,order,size=(W,H),antenna=ANT,sensorZones=(),*,anyContact=False):
    # All grid state is request-local. Legacy defaults keep previous routes stable.
    W,H=size
    NX,NY=W*S+1,H*S+1
    L=NX*NY
    def index(p):return round(p['y']*S)*NX+round(p['x']*S)
    def point(i):return (i%NX/S,(i%L//NX)/S,i//L+1)
    def stencil(radius):return ring(radius,NX)
    edges=bytearray(L)
    for y in range(NY):
        for x in range(NX):
            if min(x,y,NX-1-x,NY-1-y)<5 or (antenna and antenna[0]-.5<=x/S<=antenna[2]+.5 and antenna[1]-.5<=y/S<=antenna[3]+.5):
                edges[y*NX+x]=1
    walls=[-int(v) for v in edges]*2
    via=edges[:]
    for i in range(L):
        x,y,_=point(i)
        if min(x,y,W-x,H-y)<VIA/2+.3:via[i]=1
    groups=defaultdict(list)
    for p in pads:
        if p['net']:groups[p['net']].append(p)
    codes={n:i+1 for i,n in enumerate(sorted(groups))}
    for p in pads:
        k=codes.get(p['net'],-1)
        a,b,c,d=rect(p)
        for iy in range(max(0,floor((b-.68)*S)),min(NY,ceil((d+.68)*S)+1)):
            dy=max(b-iy/S,iy/S-d,0)
            for ix in range(max(0,floor((a-.68)*S)),min(NX,ceil((c+.68)*S)+1)):
                i=iy*NX+ix
                dist=hypot(max(a-ix/S,ix/S-c,0),dy)
                if dist<.61:via[i]=1
                if dist<.33:
                    stamp(walls,i,k)
                    if p['through']:stamp(walls,i+L,k)
    # Keep both layers clear under the AHT20 family except for outward top pad escapes.
    # Extra half-grid clearance covers diagonal steps between sample points.
    for cx,cy,angle in sensorZones:
        for iy in range(max(0,floor((cy-2.1)*S)),min(NY,ceil((cy+2.1)*S)+1)):
            for ix in range(max(0,floor((cx-2.1)*S)),min(NX,ceil((cx+2.1)*S)+1)):
                i=iy*NX+ix
                dx,dy=ix/S-cx,iy/S-cy
                if angle%180:dx,dy=dy,dx
                radius=max(abs(dx),abs(dy))
                if radius<=1.5+VIA/2+.10:via[i]=1
                if radius<=1.75:
                    walls[i+L]=-1
                    if abs(dx)<.93 or abs(dy-round(dy))>.065 or abs(dy)>1.07:
                        walls[i]=-1
        # Reserve each exit until its own net is routed. Avoid a via closing
        # the only remaining path from a neighbouring pad.
        for pad in pads:
            dx,dy=pad['x']-cx,pad['y']-cy
            if max(abs(dx),abs(dy))>1.01 or not pad['net']:continue
            step=NX*(1 if dy>0 else -1) if angle%180 else (1 if dx>0 else -1)
            for j in range(1,S+1):
                i=index(pad)+j*step
                for dv in stencil(.43):stamp(walls,i+dv,codes[pad['net']])
                for dv in stencil(.73):
                    if 0<=i+dv<L:via[i+dv]=1
    traces=[];holes=[]
    moves=[(1,10),(-1,10),(NX,10),(-NX,10),(NX+1,14),(NX-1,14),(-NX+1,14),(-NX-1,14)]
    def connect(start,target,k):
        # Search from a terminal into the growing tree, retaining a minimum via cost.
        tx=target%NX;ty=target%L//NX
        queue=[];prior={};cost={}
        for u in start:
            if walls[u] not in (0,k):continue
            heappush(queue,(0,0,u,0));prior[u]=None;cost[u]=0
        while queue:
            _,g,i,prev=heappop(queue)
            if cost[i]!=g:continue
            if i==target or (anyContact and i in tree):
                path=[]
                while i is not None:
                    path.append(i);i=prior[i]
                return path
            for step,price in moves:
                j=i+step
                if walls[j] not in (0,k):continue
                ng=g+price+(6 if prev and prev!=step else 0)
                if ng>=cost.get(j,10**8):continue
                dx=abs(tx-j%NX);dy=abs(ty-j%L//NX)
                cost[j]=ng;prior[j]=i
                heappush(queue,(ng+11*max(dx,dy)+4*min(dx,dy)+(115 if target//L!=j//L else 0),ng,j,step))
            if not via[i%L]:
                j=i+L if i<L else i-L
                ng=g+125
                if walls[j] in (0,k) and ng<cost.get(j,10**8):
                    cost[j]=ng;prior[j]=i
                    dx=abs(tx-j%NX);dy=abs(ty-j%L//NX)
                    heappush(queue,(ng+11*max(dx,dy)+4*min(dx,dy),ng,j,0))
        return []
    def commit(path,name,k):
        width=thickness(name)
        wall_ring=stencil(width/2+.13+MARGIN+.018)
        via_ring=stencil(width/2+VIA/2+MARGIN+.02)
        for i in path:
            for dv in wall_ring:stamp(walls,i+dv,k)
            for dv in via_ring:
                v=i%L+dv
                if 0<=v<L:via[v]=1
        a=path[0]
        for t in range(1,len(path)):
            b=path[t];step=b-path[t-1]
            if abs(step)==L:
                x,y,_=point(b)
                holes.append(dict(x=x,y=y,net=name))
                for dv in stencil(VIA/2+.13+MARGIN+.02):
                    stamp(walls,b%L+dv,k);stamp(walls,b%L+dv+L,k)
                for dv in stencil(VIA+MARGIN+.02):
                    v=b%L+dv
                    if 0<=v<L:via[v]=1
            elif t+1<len(path) and path[t+1]-b==step:continue
            else:
                x,y,l=point(a);u,v,_=point(b)
                traces.append(dict(x=x,y=y,u=u,v=v,layer=l,net=name,width=width))
            a=b
    for name in order:
        terminals=groups[name][:]
        if anyContact:terminals.reverse()
        p=terminals.pop(0)
        def ports(p):
            i=index(p)
            return [i,i+L] if p['through'] else [i]
        tree=set(ports(p))
        while terminals:
            def nearest(p):
                u=index(p);x=u%NX;y=u//NX
                return min((abs(v%NX-x)+abs(v%L//NX-y)+(9 if v>=L and not p['through'] else 0),v) for v in tree)
            _,target,j=min((*nearest(p),j) for j,p in enumerate(terminals))
            p=terminals.pop(j)
            starts=ports(p)
            path=connect(starts,target,codes[name])
            if not path:return None,name
            # Clip at first contact. Do not route redundant branches over existing copper.
            cut=max(j for j,v in enumerate(path) if v in tree)
            path=path[cut:]
            commit(path,name,codes[name])
            tree.update(path);tree.update(starts)
    return (traces,holes),''

def generate(pads,size=(W,H),antenna=ANT,sensorZones=()):
    order=sorted({p['net'] for p in pads if p['net']},key=lambda n:(
        {'LX':0,'FB':1,'VIN':2,'FUSED':3,'VBUS':4,'V33':6,'GND':7}.get(n,5),n))
    initial=order[:]
    # Identical deterministic attempts cannot recover. Preserve the original
    # order transitions but cache failures within this one board only.
    failed={}
    def attempt(names,any_contact=False):
        key=(tuple(names),any_contact)
        if key in failed:return None,failed[key]
        result,net=route(pads,names,size,antenna,sensorZones,anyContact=any_contact)
        if not result:
            need(net in names,'未完成布线 · 未返回有效阻塞网络。')
            failed[key]=net
        return result,net
    for _ in range(4):
        result,fail=attempt(order)
        if result:return result
        order.remove(fail);order.insert(0,fail)
    # A narrow sensor exit can make the same two nets displace one
    # another. Try interleaving signal and power nets before giving up.
    if sensorZones and len(initial)==4:
        for indices in ((0,2,3,1),(1,3,0,2),(3,2,1,0),(2,0,3,1)):
            result,fail=attempt([initial[i] for i in indices])
            if result:return result
    # A blocked nearest grid point need not isolate the tree. Reverse the
    # terminal growth direction and accept contact on the correct layer at
    # any reachable tree cell. Keep all physical obstacles and locks intact.
    for candidate in (initial,initial[::-1],order):
        result,fail=attempt(candidate,True)
        if result:return result
    blocked='、'.join(dict.fromkeys(failed.values()))
    need(False,f'未完成布线 · {blocked} · 已尝试 {len(failed)} 种路径。请调整锁位或增大板框，未生成工程。')
