"""Create a separate KiCad review board with the measured JLC pin geometry."""
import csv,json,subprocess,sys,math
from pathlib import Path
from routes import route,need,point,segments,rect,sr,ps,ss

def layers4(d):
    # Four-layer derivative: F/B routing, ground plane and 5V plane.
    d['layers']=4
    for key,pad in d['pads'].items():
        if pad['net']!='5V':continue
        x,y=pad['center']
        for r in [1.2,1.4,1.6,1.8,2]:
            for dx,dy in [(0,1),(-1,0),(1,0),(0,-1)]:
                q=point(x+dx*r,y+dy*r);seg=(x,y,*q)
                if not (.9<q[0]<d['board']['width']-.9 and .9<q[1]<d['board']['height']-.9):continue
                if any(sr((*q,*q),p['rect'])<.6 or (p['net']!='5V' and sr(seg,p['rect'])<.33) for p in d['pads'].values()):continue
                if any(math.dist(q,v['at'])<.9 for v in d['vias']):continue
                if any(ps(*q,*s)<.65+t['width']/2 or (not t['layer'] and ss(seg,s)<.33+t['width']/2) for t in d['traces'] if t['net']!='5V' for s in segments(t['points'])):continue
                d['vias'].append(dict(at=q,net='5V'))
                d['traces'].append(dict(net='5V',layer=0,width=.25,pair=[key,'plane'],length=r,points=[(x,y),q]))
                break
            else:continue
            break
    need(sum(v['net']=='5V' for v in d['vias'])>=2,'POWER_PLANE_ACCESS')

def labels(d):
    b=d['board'];taken=[]
    boxes={}
    for p in b['parts']:
        pose=d['placement'][p['ref']];w,h=p['w'],p['h']
        if pose['angle']%180:w,h=h,w
        boxes[p['ref']]=(pose['x'],pose['y'],w,h)
    taken.extend(boxes.values())
    def free(r):
        x,y,w,h=r
        return (w/2+.3<x<b['width']-w/2-.3 and h/2+.3<y<b['height']-h/2-.3 and
          all(abs(x-u)>=(w+a)/2+.08 or abs(y-v)>=(h+c)/2+.08 for u,v,a,c in taken) and
          all(sr((*v['at'],*v['at']),rect(*r))>.4 for v in d['vias']))
    out={}
    for ref,(x,y,w,h) in boxes.items():
        width=.86*len(ref)+.24
        # The SOT-223 tab and output leg share a wide trace through the body.
        # Keep its reference outside the complete outline, even when DRC permits overlap.
        external=next(p['footprint'] for p in b['parts'] if p['ref']==ref).startswith('SOT-223')
        center=ref=='U1' and not external
        if center:
            taken.remove(boxes[ref])
            taken.extend((p['center'][0],p['center'][1],p['rect']['x2']-p['rect']['x1'],p['rect']['y2']-p['rect']['y1']) for k,p in d['pads'].items() if k.startswith(ref+'.'))
        for inc in [0,.45,.9,1.35]:
            dx=w/2+width/2+.18+inc;dy=h/2+.72+inc
            opts=[(x,y+dy),(x,y-dy),(x-dx,y),(x+dx,y)]
            if center and not inc:opts.insert(0,(x,y))
            for u,v in opts:
                r=(u,v,width,1.05)
                if not free(r):continue
                if external:
                    if abs(u-x)<(width+w)/2+.5 and abs(v-y)<(h+1.05)/2+.5:continue
                    if any(sr(seg,rect(*r))<t['width']/2+.3 for t in d['traces'] if t['layer']==0 for seg in segments(t['points'])):continue
                out[ref]=point(u,v);taken.append(r);break
            if ref in out:break
        if center:taken.append(boxes[ref])
        need(ref in out,'SILK_SPACE '+ref)
    return out

def kicad(d):
    b=d['board'];w=b['width'];h=b['height']
    # XY uses the same lower-left origin for Gerber, Excellon and placement exports.
    def xy(p):return '%.6f %.6f'%(p[0],h-p[1])
    nets={n:i+1 for i,n in enumerate(sorted({p['net'] for p in d['pads'].values()}))}
    layers='(0 "F.Cu" signal)'
    need(d['layers'] in (2,4,6),'LAYER_COUNT')
    if d['layers']==6:layers+=' (1 "In1.Cu" power) (2 "In2.Cu" signal) (3 "In3.Cu" power) (4 "In4.Cu" power)'
    if d['layers']==4:layers+=' (1 "In1.Cu" power) (2 "In2.Cu" power)'
    layers+=' (31 "B.Cu" signal)'
    out=['(kicad_pcb (version 20240108) (generator "CostPilot") (general (thickness 1.6)) (paper "A4")',
         '(layers '+layers+' (35 "F.Paste" user) (37 "F.SilkS" user) (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (47 "F.CrtYd" user) (49 "F.Fab" user))',
         f'(setup (pad_to_mask_clearance 0) (aux_axis_origin 0 {h}))',
         f'(gr_rect (start 0 0) (end {w} {h}) (stroke (width 0.05) (type solid)) (fill none) (layer "Edge.Cuts"))']
    out.extend(f'(net {i} "{n}")' for n,i in nets.items())
    for p in b['parts']:
        ref=p['ref'];pose=d['placement'][ref];x,y=pose['x'],pose['y'];a=pose['angle']
        qx,qy=d['labels'][ref];dx,dy=qx-x,qy-y
        for _ in range(a//90):dx,dy=dy,-dx
        out.append(f'(footprint "CostPilot:{p["footprint"]}" (layer "F.Cu") (at {xy((x,y))} {a}) (attr smd)')
        out.append(f'(fp_text reference "{ref}" (at {dx:.6f} {-dy:.6f} 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.14))))')
        out.append(f'(fp_text value "{p["mpn"]}" (at 0 0) (layer "F.Fab") hide (effects (font (size 0.7 0.7) (thickness 0.12))))')
        for layer,ext in [('F.CrtYd',.25),('F.Fab',0)]:
            u,v=p['w']/2+ext,p['h']/2+ext
            out.append(f'(fp_rect (start {-u} {-v}) (end {u} {v}) (stroke (width 0.05) (type solid)) (fill none) (layer "{layer}"))')
        for pad in p['pads']:
            n=pad['net'];shape='oval' if pad['oval'] else 'rect'
            out.append(f'''(pad "{pad['id']}" smd {shape} (at {pad['x']} {-pad['y']} {a}) (size {pad['w']} {pad['h']}) (layers "F.Cu" "F.Paste" "F.Mask") (net {nets[n]} "{n}"))''')
        out.append(')')
    for t in d['traces']:
        need(t['layer'] in (0,1) or (d['layers']==6 and t['layer']==2),'TRACE_LAYER')
        layer=['F.Cu','B.Cu','In2.Cu'][t['layer']]
        for a,c in zip(t['points'],t['points'][1:]):
            out.append(f'(segment (start {xy(a)}) (end {xy(c)}) (width {t["width"]}) (layer "{layer}") (net {nets[t["net"]]}))')
    for v in d['vias']:
        out.append(f'(via (at {xy(v["at"])}) (size {d["viaSize"]}) (drill {d["hole"]}) (layers "F.Cu" "B.Cu") (net {nets[v["net"]]}))')
    planes={'F.Cu':'GND','B.Cu':'GND'}
    if d['layers']==4:planes.update({'In1.Cu':'GND','In2.Cu':d.get('supply','5V')})
    if d['layers']==6:planes.update({'In1.Cu':'GND','In3.Cu':d['supply'],'In4.Cu':'GND'})
    for layer,n in planes.items():
        out.append(f'''(zone (net {nets[n]}) (net_name "{n}") (layer "{layer}") (hatch edge 0.5)
          (connect_pads yes (clearance 0.25)) (min_thickness 0.2)
          (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3) (island_removal_mode 0))
          (polygon (pts (xy 0.5 0.5) (xy {w-.5} 0.5) (xy {w-.5} {h-.5}) (xy .5 {h-.5}))))''')
    return '\n'.join(out+[')'])

def build(src,target,four=False):
    r=json.loads(src.read_bytes())
    trusted=json.loads((Path(__file__).resolve().parents[2]/'frontend/src/pcb/cases.json').read_bytes())
    need(r['handoff'] and r['handoff']['input'] in trusted,'UNSUPPORTED_BOARD')
    d=route(r)
    if four:layers4(d)
    d['labels']=labels(d)
    d['copperLength']=round(sum(t['length'] for t in d['traces']),6)
    target.mkdir(parents=True,exist_ok=True)
    from library import write_lib
    write_lib(target,d)
    (target/'routes.json').write_text(json.dumps(d,indent=2,ensure_ascii=False))
    (target/'review.kicad_pcb').write_text(kicad(d))
    with (target/'BOM.csv').open('w',newline='',encoding='utf-8-sig') as f:
        wr=csv.writer(f);wr.writerow(['Ref','MPN','Supplier','Footprint','Qty'])
        for p in d['board']['parts']:wr.writerow([p['ref'],p['mpn'],p['supplier'],p['footprint'],1])
if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),'--four' in sys.argv)
