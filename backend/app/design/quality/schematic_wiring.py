"""Bounded orthogonal wiring for small schematics, using real pin geometry.
No symbol or pin coordinates are inferred. The result is a PLAN, not a native
connection certificate. Native junction creation and readback are separate.
"""
from __future__ import annotations
import heapq
import math
from .net_contract import compile_contract, ContractError

class RouteBlocked(ValueError):
    pass


def _point(value):
    if not isinstance(value,(list,tuple)) or len(value)!=2:
        raise RouteBlocked('invalid point')
    p=tuple(map(float,value))
    if not all(map(math.isfinite,p)):
        raise RouteBlocked('nonfinite point')
    return p


def _rect(value):
    if not isinstance(value,(list,tuple)) or len(value)!=4:
        raise RouteBlocked('invalid rectangle')
    r=tuple(map(float,value))
    if not all(map(math.isfinite,r)) or r[0]>=r[2] or r[1]>=r[3]:
        raise RouteBlocked('invalid rectangle')
    return r


def _inside(p,r):
    return r[0]<p[0]<r[2] and r[1]<p[1]<r[3]


def _hits(a,b,r):
    # Boundary contact is permitted: obstacles are already expanded by clearance.
    if a[0]==b[0]:
        return r[0]<a[0]<r[2] and max(min(a[1],b[1]),r[1])<min(max(a[1],b[1]),r[3])
    if a[1]==b[1]:
        return r[1]<a[1]<r[3] and max(min(a[0],b[0]),r[0])<min(max(a[0],b[0]),r[2])
    raise RouteBlocked('nonorthogonal search edge')


def _box_for_edge(a,b,c):
    return (min(a[0],b[0])-c,min(a[1],b[1])-c,max(a[0],b[0])+c,max(a[1],b[1])+c)


def _search(start,goal,bounds,obstacles,limit,bend_penalty):
    l,b,r,t=bounds
    if any(not(l<=p[0]<=r and b<=p[1]<=t) or any(_inside(p,o) for o in obstacles) for p in (start,goal)):
        raise RouteBlocked('pin inside obstacle or outside page')
    xs=sorted({l,r,start[0],goal[0],*(x for o in obstacles for x in (o[0],o[2]) if l<=x<=r)})
    ys=sorted({b,t,start[1],goal[1],*(y for o in obstacles for y in (o[1],o[3]) if b<=y<=t)})
    if len(xs)*len(ys)>limit:
        raise RouteBlocked('routing graph exceeds node budget')
    src=(xs.index(start[0]),ys.index(start[1]),0)
    dst=(xs.index(goal[0]),ys.index(goal[1]))
    best={src:0.0}; prev={}; queue=[(0.0,0.0,src)]
    while queue:
        _,cost,s=heapq.heappop(queue)
        if cost!=best.get(s): continue
        x,y,d=s; a=(xs[x],ys[y])
        if (x,y)==dst:
            points=[a]
            while s in prev:
                s=prev[s]; points.append((xs[s[0]],ys[s[1]]))
            points.reverse()
            clean=[]
            for p in points:
                if len(clean)>=2 and (clean[-2][0]==clean[-1][0]==p[0] or clean[-2][1]==clean[-1][1]==p[1]):
                    clean[-1]=p
                else: clean.append(p)
            return clean
        for nx,ny,nd in ((x-1,y,1),(x+1,y,1),(x,y-1,2),(x,y+1,2)):
            if not (0<=nx<len(xs) and 0<=ny<len(ys)): continue
            p=(xs[nx],ys[ny])
            if any(_inside(p,o) or _hits(a,p,o) for o in obstacles): continue
            step=abs(p[0]-a[0])+abs(p[1]-a[1])+(bend_penalty if d and d!=nd else 0)
            ns=(nx,ny,nd); ng=cost+step
            if ng<best.get(ns,float('inf')):
                best[ns]=ng;prev[ns]=s
                h=abs(p[0]-goal[0])+abs(p[1]-goal[1]);heapq.heappush(queue,(ng+h,ng,ns))
    raise RouteBlocked('no orthogonal path within page and clearance constraints')


def _on(p,a,b):
    return (a[0]==b[0]==p[0] and min(a[1],b[1])<=p[1]<=max(a[1],b[1])) or (a[1]==b[1]==p[1] and min(a[0],b[0])<=p[0]<=max(a[0],b[0]))


def _canonical_edges(segments, pins):
    """Split at actual endpoints and same-net crossings; deduplicate overlap."""
    points=set(pins)
    for a,b in segments: points.update((a,b))
    for a,b in segments:
        if a[1]!=b[1]: continue
        for c,d in segments:
            if c[0]!=d[0]: continue
            p=(c[0],a[1])
            if _on(p,a,b) and _on(p,c,d): points.add(p)
    edges=set()
    for a,b in segments:
        ordered=sorted(p for p in points if _on(p,a,b))
        edges.update((x,y) for x,y in zip(ordered,ordered[1:]) if x!=y)
    adjacency={}
    for a,b in edges:
        adjacency.setdefault(a,set()).add(b); adjacency.setdefault(b,set()).add(a)
    seen=set(); pending=[pins[0]]
    while pending:
        p=pending.pop()
        if p in seen: continue
        seen.add(p);pending.extend(adjacency.get(p,set())-seen)
    if not set(pins)<=seen: raise RouteBlocked('planned net has disconnected pins')
    return sorted(edges),sorted(p for p,neighbors in adjacency.items() if len(neighbors)>=3)


def plan_wiring(plan, pin_positions, body_keepouts, page_bounds, *, clearance, geometry_evidence, body_inventory_complete=False, unit='source-unit', max_nodes=20000, max_pins=64, max_searches=128):
    """Pin positions keyed by REFDES.PIN; body_keepouts are measured rects
    excluding exposed pin endpoints. All inputs in the same declared source unit.
    Singleton nets require an actual port in the inventory or another adapter;
    never generate an unlabeled hanging stub. No foreign wire crossings allowed.
    """
    if not geometry_evidence or not body_inventory_complete:
        return {'status':'BLOCKED','reason':'complete native geometry evidence required'}
    if unit not in ('source-unit','mil','mm'):
        return {'status':'BLOCKED','reason':'unsupported geometry unit'}
    try:
        if not math.isfinite(clearance) or clearance<=0 or not (1<=max_nodes<=50000) or not (1<=max_pins<=128) or not (1<=max_searches<=256):
            raise RouteBlocked('invalid routing bounds/clearance')
        if len(pin_positions)>max_pins: raise RouteBlocked('pin budget exceeded')
        contract=compile_contract(plan,pin_positions)
        pts={p:_point(v) for p,v in pin_positions.items()}
        if len(set(pts.values()))!=len(pts): raise RouteBlocked('overlapping real pin endpoints')
        bodies=[_rect(r) for r in body_keepouts]
        if not bodies: raise RouteBlocked('symbol body keepouts missing')
        bounds=_rect(page_bounds)
        if any(not(bounds[0]<=x<=bounds[2] and bounds[1]<=y<=bounds[3]) for x,y in pts.values()):
            raise RouteBlocked('real pin outside page')
        if any(_inside(p,o) for p in pts.values() for o in bodies): raise RouteBlocked('real pin inside symbol body keepout')
        orders=[sorted(contract['nets'],key=lambda n:(-len(contract['nets'][n]),n)),sorted(contract['nets'],key=lambda n:(len(contract['nets'][n]),n))]
        last='no routing attempt'; searches=0
        for order in orders:
            try:
                routes=[]; prior=[]; junctions={}
                for net in order:
                    members=contract['nets'][net]
                    if len(members)<2: raise RouteBlocked(f'{net}: singleton requires real port or explicit label adapter')
                    obstacles=bodies+[_box_for_edge(p,p,clearance) for name,p in pts.items() if name not in members]
                    obstacles += [_box_for_edge(a,b,clearance) for a,b in prior]
                    remaining=set(members[1:]); connected={members[0]}; segments=[]
                    while remaining:
                        pairs=sorted((abs(pts[a][0]-pts[b][0])+abs(pts[a][1]-pts[b][1]),a,b) for a in connected for b in remaining)
                        path=None
                        for _,a,b in pairs:
                            searches+=1
                            if searches>max_searches: raise RouteBlocked('routing search budget exceeded')
                            try: path=_search(pts[a],pts[b],bounds,obstacles,max_nodes,clearance*2);break
                            except RouteBlocked: continue
                        if not path: raise RouteBlocked(f'{net}: no feasible wiring path')
                        segments.extend(zip(path,path[1:]));connected.add(b);remaining.remove(b)
                    edges,nodes=_canonical_edges(segments,[pts[p] for p in members]);prior.extend(edges)
                    routes.append({'net':net,'paths':[[a,b] for a,b in edges]});junctions[net]=nodes
                return {'status':'PLAN_READY','schema':'WirePlan.v1','units':unit,'nets':contract['nets'],'routes':routes,'junctions':junctions,'nc_markers_required':contract['no_connect'],'geometry_evidence':geometry_evidence,'scope':'PLAN_ONLY_NATIVE_READBACK_REQUIRED'}
            except RouteBlocked as exc: last=str(exc)
        raise RouteBlocked(last)
    except (RouteBlocked,ContractError,TypeError,ValueError,OverflowError) as exc:
        return {'status':'BLOCKED','reason':str(exc)}
