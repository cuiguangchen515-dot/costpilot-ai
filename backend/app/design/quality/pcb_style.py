"""Check actual PCB centerline geometry, not copper-edge clearance or electrical DRC.
Input must be native-readback polylines in mm. Curves/arcs are unsupported here.
"""
from __future__ import annotations
import math


def review_pcb_style(tracks, placements, *, angle_tolerance_deg=0.1):
    if tracks is None or placements is None:
        return {'status':'UNKNOWN','issues':['native track/placement geometry missing']}
    issues, unknown = [], []
    if not isinstance(tracks, list) or not isinstance(placements, list) or not placements or not tracks:
        return {'status':'UNKNOWN','issues':['incomplete native geometry']}
    for i, t in enumerate(tracks):
        label = t.get('id', i)
        if t.get('kind') != 'polyline' or not isinstance(t.get('points_mm'),list):
            unknown.append(f'{label}: unsupported/unreported geometry')
            continue
        try:
            points = [tuple(map(float,p)) for p in t['points_mm']]
            if len(points)<2 or any(len(p)!=2 or not all(map(math.isfinite,p)) for p in points):
                raise ValueError('invalid point')
            dirs=[]
            for a,b in zip(points,points[1:]):
                dx,dy=b[0]-a[0],b[1]-a[1]
                if math.hypot(dx,dy)<1e-9:
                    issues.append(f'{label}: zero-length segment')
                    continue
                theta=math.degrees(math.atan2(dy,dx))%360
                if abs(theta-round(theta/45)*45)>angle_tolerance_deg:
                    issues.append(f'{label}: non-45-degree direction {theta:.3f}')
                dirs.append(theta)
            for a,b in zip(dirs,dirs[1:]):
                turn=abs((b-a+180)%360-180)
                if turn>45+angle_tolerance_deg:
                    issues.append(f'{label}: turn {turn:.3f} degrees (requires review)')
        except (ValueError,TypeError,OverflowError) as e:
            unknown.append(f'{label}: invalid polyline: {e}')
    for p in placements:
        try:
            a=float(p['rotation_deg']); ref=p['refdes']
            if not math.isfinite(a): raise ValueError('non-finite angle')
            if abs(a-round(a/90)*90)>angle_tolerance_deg:
                issues.append(f'{ref}: non-cardinal rotation {a}')
        except (KeyError,ValueError,TypeError) as e:
            unknown.append(f'placement geometry missing: {e}')
    return {'status':'FAIL' if issues else 'UNKNOWN' if unknown else 'PASS','issues':issues+unknown,'scope':'POLYLINE_STYLE_ONLY','track_count':len(tracks)}
