"""Independent review of these KiCad 10 X2/Excellon/IPC exports. No external modules."""
import hashlib,json,re,csv,math,sys
from collections import Counter
from pathlib import Path

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_bytes())
def check(v,msg):
    if not v:raise ValueError(msg)
def one(data):
    out={}
    for k,v in data:
        check(k not in out,'DUPLICATE '+k);out[k]=v
    return out

def gerber(path):
    s=path.read_text()
    check('%FSLAX46Y46*%' in s and '%MOMM*%' in s and s.strip().endswith('M02*'),'FORMAT '+path.name)
    return s
def parse_cu(s):
    pins=[];vias=[];tracks=[];net=ref=pen=pos=None
    apertures={k:(kind,float(u),float(v or u)) for k,kind,u,v in re.findall(r'%ADD(\d+)([ROC]),([\d.]+)(?:X([\d.]+))?\*%',s)}
    region=False
    for line in s.splitlines():
        if line=='G36*':region=True
        if line=='G37*':region=False
        if region:continue
        if line.startswith('%TO.P,'):ref='.'.join(line[6:-2].split(',')[:2])
        if line.startswith('%TO.N,'):net=line[6:-2]
        if line=='%TD*%':ref=net=None
        m=re.fullmatch(r'D(\d+)\*',line)
        if m:pen=apertures[m[1]]
        m=re.fullmatch(r'X(-?\d+)Y(-?\d+)D0([123])\*',line)
        if not m:continue
        pt=(int(m[1])/1e6,int(m[2])/1e6)
        if m[3]=='3':
            if ref:pins.append((ref,(net,pt,pen)))
            else:vias.append((net,pt,pen))
        if m[3]=='1':tracks.append((net,pen[1],tuple(sorted([pos,pt]))))
        pos=pt
    return one(pins),vias,tracks

def cross(d,base):
    board=read(d/'routes.json');b=board['board']
    check(b==base and board['release'] is False,'SOURCE')
    layers=4 if d.name.endswith('-4L') else 2
    check(board['layers']==layers,'LAYERS')
    for f in ('drc.json','reopen.json'):
        report=read(d/f)
        check(report['violations']==[] and report['unconnected_items']==[] and {'warning','error'}<=set(report['included_severities']),'DRC '+f)
    check(not read(d/'review.kicad_pro')['board']['design_settings']['drc_exclusions'],'EXCLUSION')
    cam=d/'cam'
    required={'F_Cu','B_Cu','F_Paste','F_Mask','B_Mask','F_Silkscreen','Edge_Cuts'}|({'In1_Cu','In2_Cu'} if layers==4 else set())
    check({f.stem[7:] for f in cam.glob('review-*.gbr')}==required,'GERBER_SET')
    g={k:gerber(cam/('review-'+k+'.gbr')) for k in required}
    for k in required:
        if k.endswith('_Cu'):
            check('G36*' in g[k] and ('%TO.N,'+('5V' if k=='In2_Cu' else 'GND')+'*%') in g[k],'PLANE '+k)
    check('D01*' in g['F_Silkscreen'],'SILK')
    boundary=[(int(x)/1e6,int(y)/1e6) for x,y in re.findall(r'X(\d+)Y(\d+)D0[12]\*',g['Edge_Cuts'])]
    check(len(boundary)==5 and boundary[0]==boundary[-1] and set(boundary)=={(0,0),(b['width'],0),(0,b['height']),(b['width'],b['height'])} and all(x==u or y==v for (x,y),(u,v) in zip(boundary,boundary[1:])),'EDGE')
    def table(name):return one((v['Ref'],v) for v in csv.DictReader((d/name).read_text(encoding='utf-8-sig').splitlines()))
    pos=table('CPL.csv');bom=table('BOM.csv')
    check(set(pos)==set(bom)==set(board['placement'])=={p['ref'] for p in b['parts']},'BOM_SET')
    expected={}
    for p in b['parts']:
        ref=p['ref'];q=bom[ref];r=pos[ref];pose=board['placement'][ref]
        check(q['Qty']=='1' and q['MPN']==r['Val']==p['mpn'] and q['Supplier']==p['supplier'] and q['Footprint']==r['Package']==p['footprint'],'PART '+ref)
        check(r['Side']=='top' and (float(r['PosX']),float(r['PosY']),float(r['Rot'])%360)==(pose['x'],pose['y'],pose['angle']),'CPL '+ref)
        check(not p['locked'] or pose==p['pose'],'LOCK')
        a=math.radians(float(r['Rot']));co=round(math.cos(a));si=round(math.sin(a))
        for pad in p['pads']:
            xy=(round(float(r['PosX'])+pad['x']*co-pad['y']*si,6),round(float(r['PosY'])+pad['x']*si+pad['y']*co,6))
            wh=(pad['w'],pad['h']) if co else (pad['h'],pad['w'])
            expected[ref+'.'+pad['id']]=(pad['net'],xy,('O' if pad['oval'] else 'R',*wh))
    copper,vias,top=parse_cu(g['F_Cu']);_,backvia,back=parse_cu(g['B_Cu'])
    check(copper==expected,'COPPER_PAD_NET_OR_SHAPE')
    for k in ['F_Paste','F_Mask']:
        check(Counter((int(x)/1e6,int(y)/1e6) for x,y in re.findall(r'X(\d+)Y(\d+)D03\*',g[k]))==Counter(v[1] for v in expected.values()),k)
    for z,tracks in enumerate([top,back]):
        actual=Counter(tracks)
        planned=Counter((t['net'],t['width'],tuple(sorted([tuple(p),tuple(q)]))) for t in board['traces'] if t['layer']==z for p,q in zip(t['points'],t['points'][1:]))
        check(planned==actual,'TRACE_DIFF '+str(actual-planned)[:160])
    for t in board['traces']:
        dx0=dy0=0
        for (x,y),(u,v) in zip(t['points'],t['points'][1:]):
            dx=round((u-x)*1e6);dy=round((v-y)*1e6)
            check((dx or dy) and (dx==0 or dy==0 or abs(dx)==abs(dy)),'NON_OCTILINEAR')
            check(not (dx0 or dy0) or dx0*dx+dy0*dy>0,'SHARP_BEND')
            dx0,dy0=dx,dy
    outer,hole=(.86,.52) if b.get('source')=='S7_NEW' else (.60,.30)
    check((board['viaSize'],board['hole'])==(outer,hole),'VIA_PROFILE')
    if b.get('source')=='S7_NEW':
        pro=read(d/'review.kicad_pro')
        rules=pro['board']['design_settings']['rules']
        for cls in pro['net_settings']['classes']:
            check((cls['via_diameter'],cls['via_drill'])==(outer,hole),'VIA_CLASS')
        check((rules['min_via_diameter'],rules['min_through_hole_diameter'])==(outer,hole),'VIA_MIN')
    want=Counter((v['net'],tuple(v['at']),('C',outer,outer)) for v in board['vias'])
    check(Counter(vias)==Counter(backvia)==want,'VIA_COPPER')
    drill=(cam/'review.drl').read_text()
    check('METRIC' in drill and drill.strip().endswith('M30') and re.findall(r'^T\d+C([\d.]+)',drill,re.M)==[f'{hole:.3f}'],'DRILL_TOOL')
    # KiCad 10 decimal metric Excellon emits 3 fractional digits, X2 copper emits 6.
    holes=Counter((float(x),float(y)) for x,y in re.findall(r'^X([\d.]+)Y([\d.]+)',drill,re.M))
    check(holes==Counter(tuple(round(k,3) for k in v[1]) for v in vias),'DRILL_COORDS')
    ipc=one((ref+'.'+num,(net,(int(x)*.00254,int(y)*.00254))) for net,ref,num,x,y in re.findall(r'^327(\S+)\s+(\w+)\s*-(\d+)\s+A01X([+-]\d+)Y([+-]\d+)',(d/'nets.d356').read_text(),re.M))
    check(set(ipc)==set(expected) and all(n==expected[k][0] and math.dist(pt,expected[k][1])<.002 for k,(n,pt) in ipc.items()),'IPC_DIFF')
    return dict(name=d.name,layers=layers,parts=len(bom),pins=len(copper),nets=len({p[0] for p in copper.values()}),segments=len(top)+len(back),vias=len(vias),gerbers=len(g),mm=board['copperLength'],drc=0,unconnected=0,release=False)
def verify(root):
    files=read(root/'manifest.json')
    check(files=={p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file() and p!=root/'manifest.json'},'FILE_DIGEST_OR_SET')
    bases={b['name']:b for b in read(root/'cases.json')}
    return [cross(root/n,bases[n.split('-')[0]]) for n in ('3V3','1V8','555','555-4L')]
if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
