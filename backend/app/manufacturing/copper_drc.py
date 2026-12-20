"""Independent geometry for the legacy intermediate two-layer exporter.

Not a native EDA DRC. Pads are exporter-aligned rectangles, traces capsules,
through vias discs on both copper layers; the sole pour is a solid rectangle.
No arbitrary padstacks, cutouts, thermals, or drill void connectivity model.
"""
from __future__ import annotations
import math

EPS = 1e-8
LAYERS = frozenset(('TOP', 'BOTTOM'))


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'invalid numeric value: {value!r}')
    return float(value)


def _positive(value):
    value = _number(value)
    if value <= 0:
        raise ValueError('nonpositive geometry')
    return value


def _point(p):
    if len(p) != 2:
        raise ValueError('invalid point')
    return tuple(map(_number, p))


def inspect_copper(layout):
    from .routing import CLEARANCE_MM, _DSU, _pad_rect, _seg_rect_distance, _seg_seg_distance, _point_seg_distance
    from .pour_guard import inspect_rectangular_pour
    result = dict(input_issues=[], shorts=[], clearances=[], edges=[], failed_nets=[], orphan_copper=[], checked_nets=0, invalid_vias=[])
    try:
        board = layout['board']; routing = layout.get('routing') or {}
        w,h = _positive(board['width_mm']),_positive(board['height_mm'])
        outline = list(map(_point,board['outline_mm']))
        if (board.get('shape')!='RECTANGLE' or len(outline)!=5 or outline[0]!=outline[-1]
                or set(outline[:-1])!={(0.,0.),(w,0.),(w,h),(0.,h)}
                or any((a[0]==b[0])==(a[1]==b[1]) for a,b in zip(outline,outline[1:]))
                or set(board['layers'])!=LAYERS):
            raise ValueError('only origin-based rectangular two-layer board supported')
        if any(board.get(k) for k in ('holes','cutouts','keepouts')) or any(layout.get(k) for k in ('holes','cutouts','keepouts')):
            raise ValueError('unsupported board holes/cutouts/keepouts')
        gap=max(CLEARANCE_MM,_positive(routing.get('clearance_mm',CLEARANCE_MM)))
        shapes=[]; ids=set(); pad_nets={}; declared={}
        def add(id_,net,layers,kind,geom):
            if not isinstance(id_,str) or not id_.strip() or id_ in ids:
                raise ValueError(f'duplicate or empty copper ID: {id_}')
            if not isinstance(net,str) or not net.strip() or net=='UNKNOWN':
                raise ValueError(f'unknown net: {id_}')
            ids.add(id_); shapes.append((id_,net,frozenset(layers),kind,geom))
        for net in layout['nets']:
            name=net['name']
            if not isinstance(name,str) or not name.strip() or name=='UNKNOWN' or name in declared:
                raise ValueError('duplicate or invalid declared net')
            refs=net['pads']
            if not refs or len(refs)!=len(set(refs)):
                raise ValueError(f'empty or duplicate pad references: {name}')
            declared[name]=set(refs)
        for comp in layout['components']:
            for pad in comp['pads']:
                if (pad.get('layer')!='TOP' or any(pad.get(k) for k in ('hole','drill_mm','layers'))
                        or pad.get('shape','RECT') not in ('RECT','RECTANGLE')):
                    raise ValueError(f'unsupported padstack: {pad["pad_id"]}')
                _number(pad['x_mm']); _number(pad['y_mm'])
                if len(pad['size_mm'])!=2: raise ValueError('invalid pad dimensions')
                for v in pad['size_mm']: _positive(v)
                pid=pad['pad_id']; net=pad['net']
                add('PAD:'+pid,net,['TOP'],'rect',_pad_rect(pad)); pad_nets[pid]=net
        if not pad_nets: raise ValueError('no pads')
        actual={name:{p for p,n in pad_nets.items() if n==name} for name in set(pad_nets.values())}
        if actual!=declared: raise ValueError('declared netlist differs from actual pad memberships')
        for via in routing.get('vias') or []:
            if set(via['layers'])!=LAYERS: raise ValueError('only through vias supported')
            x,y=_number(via['x_mm']),_number(via['y_mm']); dia=_positive(via['diameter_mm']); drill=_positive(via['drill_mm'])
            if drill>=dia or min(x,y,w-x,h-y)<0.8: result['invalid_vias'].append(via['id'])
            add('VIA:'+via['id'],via['net'],LAYERS,'disc',(x,y,dia/2))
        for trace in routing.get('traces') or []:
            if trace['layer'] not in LAYERS: raise ValueError('unsupported trace layer')
            points=list(map(_point,trace['points'])); radius=_positive(trace['width_mm'])/2
            if len(points)<2: raise ValueError('trace has fewer than two points')
            segments=[(*a,*b) for a,b in zip(points,points[1:]) if a!=b]
            if not segments: raise ValueError('zero-length trace')
            add('TRACE:'+trace['id'],trace['net'],[trace['layer']],'capsules',(segments,radius))
        pour=routing.get('pour')
        if pour:
            problems=inspect_rectangular_pour(layout)
            if any(p['kind'].startswith('UNSUPPORTED') for p in problems): raise ValueError('unsupported pour geometry')
            points=list(map(_point,pour['polygon'])); xs,ys=zip(*points)
            add('POUR',pour['net'],['BOTTOM'],'rect',dict(x1=min(xs),x2=max(xs),y1=min(ys),y2=max(ys)))
        if any(s[1] not in declared for s in shapes): raise ValueError('copper refers to undeclared net')
    except (KeyError,TypeError,ValueError,OverflowError,AttributeError) as exc:
        result['input_issues'].append(str(exc)); return result

    def rect_distance(a,b):
        return math.hypot(max(a['x1']-b['x2'],b['x1']-a['x2'],0),max(a['y1']-b['y2'],b['y1']-a['y2'],0))
    def point_rect(x,y,r):
        return math.hypot(max(r['x1']-x,x-r['x2'],0),max(r['y1']-y,y-r['y2'],0))
    def distance(ka,a,kb,b):
        if ka=='rect' and kb=='rect': return rect_distance(a,b)
        if ka=='disc' and kb=='disc': return math.hypot(a[0]-b[0],a[1]-b[1])-a[2]-b[2]
        if ka=='disc' and kb=='rect': return point_rect(a[0],a[1],b)-a[2]
        if ka=='capsules' and kb=='rect': return min(_seg_rect_distance(s,b) for s in a[0])-a[1]
        if ka=='capsules' and kb=='disc': return min(_point_seg_distance(b[0],b[1],*s) for s in a[0])-a[1]-b[2]
        if ka=='capsules' and kb=='capsules': return min(_seg_seg_distance(s,t) for s in a[0] for t in b[0])-a[1]-b[1]
        return distance(kb,b,ka,a)
    def bounds(kind,g):
        if kind=='rect': return g['x1'],g['y1'],g['x2'],g['y2']
        if kind=='disc': x,y,r=g; return x-r,y-r,x+r,y+r
        segs,r=g; xs=[s[i] for s in segs for i in (0,2)]; ys=[s[i] for s in segs for i in (1,3)]
        return min(xs)-r,min(ys)-r,max(xs)+r,max(ys)+r
    dsu=_DSU()
    for i,(id_,net,layers,kind,g) in enumerate(shapes):
        dsu.add(id_)
        x1,y1,x2,y2=bounds(kind,g)
        if min(x1,y1,w-x2,h-y2)+EPS<gap: result['edges'].append(id_)
        for other,othernet,otherlayers,okind,og in shapes[i+1:]:
            if not layers & otherlayers: continue
            d=distance(kind,g,okind,og)
            if net==othernet:
                if d<=EPS: dsu.union(id_,other)
                continue
            item=dict(a=id_,a_net=net,b=other,b_net=othernet,distance_mm=round(d,6),required_mm=gap,layers=sorted(layers&otherlayers))
            if d<=EPS: result['shorts'].append(item)
            elif d+EPS<gap: result['clearances'].append(item)
    for name,refs in sorted(declared.items()):
        roots={dsu.find('PAD:'+p) for p in refs}
        if len(refs)>=2:
            result['checked_nets']+=1
            if len(roots)!=1: result['failed_nets'].append(name)
        for id_,net,*_ in shapes:
            if net==name and not id_.startswith('PAD:') and dsu.find(id_) not in roots:
                result['orphan_copper'].append(id_)
    return result
