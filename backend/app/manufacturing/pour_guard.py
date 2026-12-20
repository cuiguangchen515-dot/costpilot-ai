"""Conservative geometry guard for the *existing* rectangular bottom-plane exporter.
Not an EDA fill engine; never assumes a POUR boundary is a native POURED result.
All coordinates in mm. Unsupported geometry fails closed.
"""
from __future__ import annotations
import math


def inspect_rectangular_pour(layout):
    routing = layout.get('routing') or {}
    pour = routing.get('pour')
    if not pour:
        return []
    issues = []
    def issue(kind, obj, distance=None, required=None):
        issues.append({'kind': kind, 'object': obj, 'distance_mm': distance, 'required_mm': required})
    try:
        if pour['layer'] != 'BOTTOM' or not str(pour['net']).strip():
            raise ValueError('only bottom solid plane supported')
        # The current Gerber exporter emits one solid rectangle, not holes or cutouts.
        points = [tuple(map(float, p)) for p in pour['polygon']]
        if len(points) != 5 or points[0] != points[-1] or any(len(p) != 2 or not all(map(math.isfinite, p)) for p in points):
            raise ValueError('expected closed four-corner rectangle')
        xs, ys = {p[0] for p in points}, {p[1] for p in points}
        if len(xs) != 2 or len(ys) != 2 or len(set(points[:-1])) != 4 or any((a[0] == b[0]) == (a[1] == b[1]) for a,b in zip(points,points[1:])):
            raise ValueError('non-axis-aligned or self-intersecting plane')
        x1,x2 = sorted(xs); y1,y2 = sorted(ys)
        from .routing import CLEARANCE_MM, POUR_INSET_MM, _seg_rect_distance, _trace_segments
        clearance = max(float(pour['clearance_mm']), CLEARANCE_MM)
        if not math.isfinite(clearance) or clearance <= 0: raise ValueError('invalid clearance')
        w,h = float(layout['board']['width_mm']), float(layout['board']['height_mm'])
        if not all(map(math.isfinite,(w,h))) or min(w,h)<=0: raise ValueError('invalid board')
        outline = [tuple(map(float,p)) for p in layout['board']['outline_mm']]
        if len(outline)!=5 or outline[0]!=outline[-1] or set(outline[:-1])!={(0.,0.),(w,0.),(w,h),(0.,h)} or any((a[0]==b[0])==(a[1]==b[1]) for a,b in zip(outline,outline[1:])):
            raise ValueError('only origin-based rectangular board supported')
        edge = min(x1,y1,w-x2,h-y2)
        if edge + 1e-9 < POUR_INSET_MM: issue('BOARD_EDGE','POUR',edge,POUR_INSET_MM)
        rect = dict(x1=x1,y1=y1,x2=x2,y2=y2)
        def check(obj, net, d):
            if not math.isfinite(d): raise ValueError('invalid geometry distance')
            if net == pour['net']: return
            if d <= 1e-9: issue('SHORT',obj,d,clearance)
            elif d + 1e-9 < clearance: issue('CLEARANCE',obj,d,clearance)
        for via in routing.get('vias') or []:
            x,y,r = float(via['x_mm']),float(via['y_mm']),float(via['diameter_mm'])/2
            if not all(map(math.isfinite,(x,y,r))) or r<=0: raise ValueError('invalid via')
            check(via['id'], via['net'], math.hypot(max(x1-x,0,x-x2),max(y1-y,0,y-y2))-r)
        for trace in routing.get('traces') or []:
            if trace.get('layer') not in ('TOP','BOTTOM'): raise ValueError('unknown trace layer')
            if trace['layer']!='BOTTOM': continue
            width=float(trace['width_mm'])
            segments=_trace_segments(trace)
            if not math.isfinite(width) or width<=0 or not segments or any(not all(map(math.isfinite,s)) for s in segments): raise ValueError('invalid trace')
            for seg in segments: check(trace['id'],trace['net'],_seg_rect_distance(seg,rect)-width/2)
        for comp in layout['components']:
            for pad in comp['pads']:
                # Existing exporter only supports top SMD pads. Refuse THT/bottom pad assumptions.
                if pad.get('layer')!='TOP' or pad.get('hole') or pad.get('drill_mm') or pad.get('layers'):
                    issue('UNSUPPORTED_PADSTACK',pad['pad_id'])
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        issue('UNSUPPORTED_GEOMETRY',str(exc))
    return issues
