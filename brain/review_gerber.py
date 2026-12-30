"""Gerber X2 review layers for the linked board. All dimensions are millimetres."""
import re
from intake_files import need
from pcb_router import VIA, DRILL, transform
from sheet_packages import pattern

# Stroked reference lettering. The generator only accepts the supported ref alphabet.
# Explicit paths on a 3 by 5 grid, using hex digits for the two bottom rows.
FONT={'W':'0c7e2','0':'02ec0','1':'41d ce','2':'0286ce','3':'02ec 68','4':'068 2e',
 '5':'2068ec','6':'206ce86','7':'02d','8':'02ec0 68','9':'ce2068',
 'U':'0ce2','B':'0c 01576 67bdc','Z':'02ce','C':'20ce','S':'2068ec',
 'R':'0c 01576 7e','F':'20c 68','J':'02ec9','D':'0c 015bdc',
 'L':'0ce','Q':'015bdc0 7e'}

def strokes(ref,x,y):
    for j,ch in enumerate(ref):
        for path in FONT[ch].split():
            pts=[(x+(j-(len(ref)-1)/2)*.69+(i%3-1)*.21,y+(i//3-2)*.18)
                 for i in map(lambda h:int(h,16),path)]
            for a,b in zip(pts,pts[1:]):
                yield ('C',.115),a,b

def xy(point,height=40):
    return 'X%dY%d'%(round(point[0]*1e6),round((height-point[1])*1e6))

def encode(function,objects,height=40):
    apertures={a:n for n,a in enumerate(sorted(set(a for a,_,_ in objects)),10)}
    polarity='Negative' if function.startswith('Soldermask') else 'Positive'
    rows=['G04 CostPilot REVIEW ONLY - NOT FOR FABRICATION*','%FSLAX36Y36*%','%MOMM*%',
          '%TF.FileFunction,'+function+'*%','%TF.Part,Single*%']
    if not function.startswith(('Profile','Plated')):rows.append('%TF.FilePolarity,'+polarity+'*%')
    for (shape,*sizes),n in apertures.items():
        rows.append(f'%ADD{n}{shape},'+'X'.join(f'{s:.6f}' for s in sizes)+'*%')
    rows.extend(['%LPD*%','G01*'])
    last=None
    for a,p,q in objects:
        if a!=last:rows.append(f'D{apertures[a]}*')
        last=a
        if q is None:rows.append(xy(p,height)+'D03*')
        else:rows.extend([xy(p,height)+'D02*',xy(q,height)+'D01*'])
    return ('\n'.join(rows+['M02*',''])).encode('ascii')

def readback(raw,width=50,height=40):
    """Decode only this writer's absolute, linear, positive-object subset."""
    data=raw.decode('ascii').splitlines()
    need(data[1:3]==['%FSLAX36Y36*%','%MOMM*%'] and data[-1]=='M02*','Gerber 单位或结束标记错误。')
    sizes={};ap=None;start=None;seen=[]
    for line in data[3:-1]:
        if line.startswith('%ADD'):
            n,shape,params=re.fullmatch(r'%ADD(\d+)([RC]),([0-9.X]+)\*%',line).groups()
            sizes[n]=(shape,*map(float,params.split('X')))
        elif line.startswith('D'):ap=sizes[line[1:-1]]
        elif line.startswith('X'):
            x,y,cmd=re.fullmatch(r'X(-?\d+)Y(-?\d+)D0([123])\*',line).groups()
            pt=(int(x),height*1000000-int(y))
            need(ap and 0<=pt[0]<=width*1000000 and 0<=pt[1]<=height*1000000,'Gerber 坐标越界。')
            if cmd=='2':start=pt
            elif cmd=='1':
                need(start is not None and start!=pt,'Gerber 线段错误。')
                seen.append((ap,start,pt));start=None
            else:seen.append((ap,pt,None))
        else:need(line in ('G01*','%LPD*%') or line.startswith('%TF.'),'Gerber 指令异常。')
    return seen

def generate(board,parts):
    layers={};counts={}
    width,height=board['width'],board['height']
    def add(key,func,objs):
        raw=encode(func,objs,height)
        pos=lambda p:None if p is None else tuple(round(v*1e6) for v in p)
        expected=[((a[0],*(round(x,6) for x in a[1:])),pos(p),pos(q)) for a,p,q in objs]
        need(readback(raw,width,height)==expected,'Gerber 回读失败 · '+key)
        layers['Gerber-REVIEW/'+key+'.gbr']=raw
        counts[key]=len(expected)
    holes=[];legend=[]
    loc={a['ref']:a for a in board['parts']}
    for component in parts:
        a=loc[component['ref']]
        legend.extend(strokes(a['ref'],*a['label']))
        for n,u,v,w,h,*hole in pattern(component)[1]:
            if not hole:continue
            x,y,_,_=transform(a['x'],a['y'],a['angle'],u,v,w,h)
            length,diam=hole
            if length==diam:holes.append((('C',diam),(x,y),None))
            else:
                # The only supported slot is J1.SH, relative angle 90 degrees.
                need(a['value']=='USB4125' and n=='SH' and a['angle']==270,'槽孔方向待人工确认。')
                dx=(length-diam)/2
                holes.append((('C',diam),(x-dx,y),(x+dx,y)))
    for v in board['vias']:holes.append((('C',DRILL),(v['x'],v['y']),None))
    need(len(holes)==len(board['vias'])+sum(p['through'] for p in board['pads']),'通孔计数不一致。')
    for side,label in [(1,'Top'),(2,'Bot')]:
        tracks=[(('C',t['width']),(t['x'],t['y']),(t['u'],t['v'])) for t in board['tracks'] if t['layer']==side]
        lands=[p for p in board['pads'] if side==1 or p['through']]
        def rects(delta):
            return [(('R',p['w']+delta,p['h']+delta),(p['x'],p['y']),None) for p in lands]
        vias=[(('C',VIA),(v['x'],v['y']),None) for v in board['vias']]
        add('Copper-'+label,f'Copper,L{side},'+label,tracks+rects(0)+vias)
        add('Mask-'+label,'Soldermask,'+label,rects(.08))
    edge=[(0,0),(width,0),(width,height),(0,height),(0,0)]
    add('Profile','Profile,NP',[(('C',.05),a,b) for a,b in zip(edge,edge[1:])])
    add('Plated','Plated,1,2,PTH',holes)
    add('Designators','Legend,Top',legend)
    return layers,counts
