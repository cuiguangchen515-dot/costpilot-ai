"""Bounded BUS4/6 layout candidates for the generated, unfilled templates only."""
from copy import deepcopy
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory
import core_tools as c
import quality as q
import lettering
from quality import check, one, items

# Internal coordinates in mm, measured from the lower left of the fixed 48 x 32 board.
def mm(x):
    return round(x*q.MM,5)

def point(v,p=''):
    return mm(v[p+'X' if p else 'x']), round(32+mm(v[p+'Y' if p else 'y']),5)

def place(v,xy,p=''):
    x,y=xy
    v[p+'X' if p else 'x']=round(x/q.MM,7)
    v[p+'Y' if p else 'y']=round((y-32)/q.MM,7)

def rect(r):
    return tuple(round(mm(x)+(32 if i%2 else 0),5) for i,x in enumerate(r))

def segment(v):
    return point(v,'start'),point(v,'end')

def dist(p,a,b):
    x,y=p[0]-a[0],p[1]-a[1]
    u,v=b[0]-a[0],b[1]-a[1]
    t=max(0,min(1,(x*u+y*v)/(u*u+v*v or 1)))
    return hypot(x-u*t,y-v*t)

def gap(a,b,u,v):
    def side(p,r,s):
        return (r[0]-p[0])*(s[1]-p[1])-(r[1]-p[1])*(s[0]-p[0])
    if side(a,b,u)*side(a,b,v)<0 and side(u,v,a)*side(u,v,b)<0:
        return 0
    return min(dist(a,u,v),dist(b,u,v),dist(u,a,b),dist(v,a,b))

def to_box(a,b,r):
    x,y,u,v=r
    if any(x<=s<=u and y<=t<=v for s,t in (a,b)):
        return 0
    pts=[(x,y),(x,v),(u,v),(u,y),(x,y)]
    return min(gap(a,b,i,j) for i,j in zip(pts,pts[1:]))

def pads(doc):
    pcb=c.bridge.pcb_of(doc)
    nets=c.pin_map(pcb)
    for name,(comp,props) in c.attrs(pcb).items():
        lib=doc['FOOTPRINT',props['Footprint']]
        for _,v in items(lib,'PAD'):
            pin=name+'.'+v['num']
            pad=v['defaultPad']
            r=q.box(v['centerX'],v['centerY'],pad['width'],pad['height'])
            yield pin,nets[pin],rect(q.transform(comp,r))

def projections(pcb):
    # Display-only overlap of top copper and silk, independent of the S9.6 score.
    lines=[(*segment(v),mm(v['width'])/2) for _,v in items(pcb,'LINE') if v['layerId']==1]
    return sorted(v['value'] for _,v in items(pcb,'ATTR') if v['key']=='Designator'
                  and any(to_box(a,b,rect(q.silk_box(v)))<=r for a,b,r in lines))

def features(pcb):
    for i,v in items(pcb,'VIA'):
        p=point(v,'center')
        yield i,v['netName'],p,p,mm(v['viaDiameter'])/2,None
    for i,v in items(pcb,'LINE'):
        yield i,v['netName'],*segment(v),mm(v['width'])/2,v['layerId']

def inspect_copper(doc,branches):
    """Check modified primitives only. Plane fill and full rules remain native checks."""
    pcb=c.bridge.pcb_of(doc)
    copper={i:r for i,*r in features(pcb)}
    lands={i:(n,r) for i,n,r in pads(doc)}
    clearance=10
    def test(d,kind):
        nonlocal clearance
        clearance=min(d,clearance)
        check(d>=.18-1e-6,'LOCAL_CLEARANCE_'+kind)
    for uid,via,pin in branches:
        net,a,b,r,layer=copper[uid]
        via_net,u,v,rv,all_layers=copper[via]
        pad_net,box=lands[pin]
        check(net==via_net==pad_net and layer==1 and all_layers is None and a==u
              and r==.125 and rv==.43 and a!=b and to_box(b,b,box)==0,'BRANCH_'+pin)
        check(min(b[0]-box[0],box[2]-b[0],b[1]-box[1],box[3]-b[1])>=r,'PAD_LANDING')
        for k in (uid,via):
            name,s,t,w,z=copper[k]
            for j,(other,h,l,radius,other_z) in copper.items():
                if k==j or (z and other_z and z!=other_z):continue
                if name!=other or (z is None and other_z is None):
                    test(gap(s,t,h,l)-w-radius,'TRACK_OR_VIA')
            for ref,(other,area) in lands.items():
                if name!=other or z is None:
                    test(to_box(s,t,area)-w,'PAD')
    for pin,(net,area) in lands.items():
        if not pin.startswith('C1.'):continue
        for other,h,l,radius,z in copper.values():
            if z in (1,None) and (other!=net or z is None):
                test(to_box(h,l,area)-radius,'C1')
        for other,(_,r) in lands.items():
            if pin!=other:
                test(hypot(max(0,area[0]-r[2],r[0]-area[2]),max(0,area[1]-r[3],r[1]-area[3])),'LAND')
    return round(clearance,4)

def change(doc,xy,groups):
    pcb=c.bridge.pcb_of(doc)
    parts=c.attrs(pcb)
    comp=parts['C1'][0]
    cid=one(i for i,v in items(pcb,'COMPONENT') if v is comp)
    check(not comp['locked'] and point(comp)==(10,13),'C1_TEMPLATE')
    x,y=xy
    place(comp,xy)
    for _,a in items(pcb,'ATTR'):
        if a['parentId']==cid and a['key'] not in ('Device','Footprint'):
            u,v=point(a)
            place(a,(u+x-10,v+y-13))
    vias={point(v,'center'):(i,v) for i,v in items(pcb,'VIA')}
    lines={point(v,'start'):(i,v) for i,v in items(pcb,'LINE') if v['netName'] in ('VCC','GND')}
    branches=[]
    def route(old,via_id,anchor,end,pin):
        uid,line=lines[old]
        place(line,anchor,'start')
        place(line,end,'end')
        branches.append((uid,via_id,pin))
    for side,number in [(-1,1),(1,2)]:
        old=(10+2.25*side,13)
        uid,v=vias[old]
        anchor=(x+2.25*side,y)
        place(v,anchor,'center')
        route(old,uid,anchor,(x+side,y),'C1.'+str(number))
    # One retained through via between each IC supply and its local capacitor.
    for i,u,h in [(2,13.75,29),(3,25.75,28),(4,35.75,26)]:
        if i not in groups:continue
        high=(u,h+1.25)
        low=(u+2.5,h-2.125)
        keep,v=vias[low]
        drop,w=vias[high]
        check(v['netName']==w['netName']=='VCC' and not (v['locked'] or w['locked']),'VIA_TEMPLATE')
        anchor=(u,h-1.125)
        place(v,anchor,'center')
        pcb.remove(('VIA',drop,w))
        route(high,keep,anchor,(u,h),'C%d.1'%i)
        route(low,keep,anchor,(u,h-2.125),'U%d.8'%i)
    return branches

def allowed(before,after,branches,groups):
    # Reverse only the explicitly permitted PCB mutations and compare the entire document.
    original=c.bridge.pcb_of(before)
    restored=deepcopy(after)
    board=c.bridge.pcb_of(restored)
    ref=one(v['parentId'] for _,v in items(original,'ATTR') if v['key']=='Designator' and v['value']=='C1')
    attr={i for i,v in items(original,'ATTR') if v['parentId']==ref and v['key'] not in ('Device','Footprint')}
    lines={i for i,_,_ in branches}
    vias={i for _,i,_ in branches}
    removed={i for i,v in items(original,'VIA') if v['netName']=='VCC'
             and point(v,'center') in { {2:(13.75,30.25),3:(25.75,29.25),4:(35.75,27.25)}[g] for g in groups}}
    check(len(removed)==len(groups) and len(lines)==2+2*len(groups) and len(vias)==2+len(groups),'CHANGE_SET')
    for index,row in enumerate(original):
        kind,uid,old=row
        if kind=='VIA' and uid in removed:
            board.insert(index,row)
            continue
        k,i,new=board[index]
        check((k,i)==(kind,uid),'PCB_ORDER')
        fields=()
        if (kind=='COMPONENT' and uid==ref) or (kind=='ATTR' and uid in attr):
            fields=('x','y')
        if kind=='LINE' and uid in lines:
            fields=('startX','startY','endX','endY')
        if kind=='VIA' and uid in vias:
            fields=('centerX','centerY')
        for field in fields:
            new[field]=old[field]
    check(restored==before,'UNRELATED_DRIFT')

def search(base):
    results=[]
    blocked={}
    for xy in [(12,16),(10,16),(12,13)]:
        for mask in range(1,8):
            groups=[i for i in [2,3,4] if mask & (1<<(i-2))]
            draft=deepcopy(base)
            branches=change(draft,xy,groups)
            try:
                clearance=inspect_copper(draft,branches)
            except ValueError as err:
                if not str(err).startswith('LOCAL_CLEARANCE_'):raise
                blocked[str(err)]=blocked.get(str(err),0)+1
                continue
            grade=q.evaluate(draft)
            if grade['decision']!='GEOMETRY_OK' or grade['issues'] or projections(c.bridge.pcb_of(draft)):
                blocked['GEOMETRY_OR_PROJECTION']=blocked.get('GEOMETRY_OR_PROJECTION',0)+1
                continue
            m=grade['metrics']
            rank=(grade['score'],-m['signalVias'],-m['lengthMm'],clearance)
            results.append((rank,xy,groups,branches,draft))
    check(results,'NO_FEASIBLE_LAYOUT')
    rank,xy,groups,branches,draft=max(results,key=lambda x:x[0])
    allowed(base,draft,branches,groups)
    return draft,dict(c1From=[10,13],c1To=list(xy),sharedVcc=groups,
                      evaluated=21,eligible=len(results),rejected=blocked,
                      localMinGapMm=rank[-1],clearanceFloorMm=.18,topTraceLabelHits=[])

def make(source,folder,title,layers):
    check(type(layers)==int and layers in (4,6),'PROFILE')
    key='BUS'+str(layers)
    params=one(p for p in c.CATALOG['BUS'] if p['layers']==layers)
    with TemporaryDirectory() as tmp:
        baseline=Path(tmp)/source.name
        c._materialize(params,baseline)
        check(c.docs(source)==c.docs(baseline),'SOURCE_DRIFT')
        corrected,edits=lettering.make(source,tmp,'CP96_CHECK_'+key)
        base=c.docs(corrected)
        intermediate=q.evaluate(base)
        check(intermediate['decision']=='BLOCKED' and not intermediate['issues'],'BASE_GATE')
        candidate,details=search(base)
        for (kind,_),rows in candidate.items():
            if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
                one(v for _,v in items(rows,'META'))['title']=title
        c.sync_new_frame(candidate,title)
        out=Path(tmp)/(title+'.epro2')
        c.bridge.encode(source,candidate,out)
        actual=c.docs(out)
        check(actual==candidate,'READBACK')
        counts=c.audit(out,c.pin_map(c.bridge.pcb_of(base)))
        final=q.evaluate(actual)
        old,new=intermediate['metrics'],final['metrics']
        check(final['decision']=='GEOMETRY_OK' and final['score']>intermediate['score']
              and new['aligned']>old['aligned'] and new['lengthMm']<old['lengthMm']
              and new['signalVias']<old['signalVias'] and new['offAxis']==0,'NO_IMPROVEMENT')
        details.update(views=[preview(base),preview(actual)],profile=key,textOnlyScore=intermediate['score'],counts=counts,
                       requiresRepour=True,nativeDRC='NOT_RUN',release=False)
        dest=Path(folder)/out.name
        with dest.open('xb') as f:
            f.write(out.read_bytes())
    return dest,edits,details

def preview(doc):
    pcb=c.bridge.pcb_of(doc)
    return dict(power=[segment(v) for _,v in items(pcb,'LINE') if v['netName']=='VCC'],
                vias=[point(v,'center') for _,v in items(pcb,'VIA') if v['netName']=='VCC'],
                labels={name:point(comp) for name,(comp,_) in c.attrs(pcb).items()})
