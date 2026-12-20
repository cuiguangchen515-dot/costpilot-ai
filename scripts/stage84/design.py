"""Small 3.3 V review designs. Schematic and physical data share the same pin map."""
import sys,math,json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'stage7'))
from build import silk,need,save,read,write_lib,kicad,sch,uid
from routes import pads
from pinroles import pinroles
lands=read(HERE.parent/'stage7/lands.json')
lands['SO16']=read(HERE/'so16.json')
from board import segments,rect,sr
def fast_labels(d):
    b=d['board'];boxes={}
    for p in b['parts']:
        t=d['placement'][p['ref']];w,h=p['w'],p['h']
        if t['angle']%180:w,h=h,w
        boxes[p['ref']]=(t['x'],t['y'],w,h)
    taken=list(boxes.values());out={}
    for ref,(x,y,w,h) in boxes.items():
        near=[s for t in d['traces'] if t['layer']==0 for s in segments(t['points']) if min(s[::2])-12<x<max(s[::2])+12 and min(s[1::2])-12<y<max(s[1::2])+12]
        vv=[v for v in d['vias'] if abs(v['at'][0]-x)<12 and abs(v['at'][1]-y)<12]
        tw,th=.86*len(ref)+.26,1.1
        options=[]
        for extra in [0,.4,.8,1.2,1.6,2,2.4]:
            if options and min(options)[0]<extra:break
            dx=(w+tw)/2+.28+extra;dy=(h+th)/2+.28+extra
            for offset in (0,.5,-.5,1,-1,1.5,-1.5,2,-2,3,-3):
                if options and min(options)[0]<extra+abs(offset)*.7:break
                for i,(u,v) in enumerate([(x+offset,y+dy),(x+offset,y-dy),(x-dx,y+offset),(x+dx,y+offset)]):
                    if min(u-tw/2,b['width']-u-tw/2,v-th/2,b['height']-v-th/2)<.32:continue
                    if any(abs(u-a)<(tw+l)/2+.1 and abs(v-c)<(th+k)/2+.1 for a,c,l,k in taken):continue
                    box=rect(u,v,tw,th)
                    if any(sr((*via['at'],*via['at']),box)<d['viaSize']/2+.18 for via in d['vias']):continue
                    over=any(sr(s,box)<.175 for s in near if min(s[::2])-tw/2-1<u<max(s[::2])+tw/2+1 and min(s[1::2])-2<v<max(s[1::2])+2)

                    options.append((extra+abs(offset)*.7+i*.09+over*1.35,round(u,6),round(v,6)))
        need(options,'SILK_SPACE '+ref)
        _,u,v=min(options);taken.append((u,v,tw,th));out[ref]=(u,v)
    return out

def design(case):
    need(case in ('BUS','ADC','NODE'),'PROFILE')
    node=case=='NODE';bus=case!='ADC';adc=case!='BUS'
    w,h={'BUS':(48,32),'ADC':(48,38),'NODE':(74,54)}[case]
    parts=[];place={};sheet={}
    def add(ref,pkg,model,val,nets,x,y,sx,sy,names='',a=0):
        nets=nets.split();pins=names.split() if names else ['P'+str(i+1) for i in range(len(nets))]
        rows=lands[pkg]['pads'];need(len(nets)==len(pins)==len(rows),'COUNT '+ref)
        ps=[dict(id=str(i),net=nets[i-1],name=pins[i-1],x=u,y=v,w=l,h=m,oval=False) for i,u,v,l,m in rows]
        roles=pinroles(case,ref)
        need(not roles or len(roles)==len(ps),'PIN_ROLES')
        for pad,role in zip(ps,roles):pad['role']=role
        width=max(2*abs(p['x'])+p['w'] for p in ps)
        height=max(2*abs(p['y'])+p['h'] for p in ps)
        height=max(height,{'SO8':5,'SO14':8.75,'SO16':10}.get(pkg,2.54*len(rows) if pkg.startswith('J') else 0))
        place[ref]=dict(x=x,y=y,angle=a)
        sheet[ref]=[sx,sy]
        parts.append(dict(ref=ref,mpn=model,footprint='CP84_'+pkg,value=val,supplier='UNBOUND',pkg=pkg,
                     w=width,h=height,pads=ps,pose=place[ref],group=case))
    def port(r,nets,x,y,sx,sy):
        k=len(nets.split());add(r,'J'+str(k),'Header_1x0'+str(k)+'_SMD_2.54','1x0'+str(k),nets,x,y,sx,sy)
    def cap(i,n,x,y,sx,sy,val='100n'):
        add('C'+str(i),'C8' if val=='10u' else 'C',val+' X7R 16V',val,n+' GND',x,y,sx,sy)
    def res(i,n,x,y,sx,sy,val='4k7'):
        add('R'+str(i),'R',val+' 1%',val,n,x,y,sx,sy)
    if bus:
        if node:port('J1','VCC GND',4,26,31,42)
        else:port('J1','VCC SDA SCL GND',4,16,31,42)
        add('U2','SO8','LM75BD','LM75B','SDA SCL ALERT GND GND GND GND VCC',12,h-7,105,48,'SDA SCL OS GND A2 A1 A0 VCC')
        cap(2,'VCC',14.5,h-3,105,74)
        add('U3','SO8','24LC32A-I/SN','24LC32A','GND GND GND GND SDA SCL GND VCC',24,h-8,185,48,'A0 A1 A2 VSS SDA SCL WP VCC')
        cap(3,'VCC',26.5,h-4,185,74)
        add('U4','SO8','PCA9536D','PCA9536','IO0 IO1 IO2 GND IO3 SCL SDA VCC',34,h-10,266,48,'IO0 IO1 IO2 VSS IO3 SCL SDA VDD')
        cap(4,'VCC',36.5,h-6,266,74)
        port('J2','VCC IO0 IO1 IO2 IO3 ALERT GND',44,h-12,360,51)
        for i,n in enumerate(['SDA','SCL','ALERT']):res(i+1,'VCC '+n,18.4,h-5-i*3,75+52*i,99)
        if not node:cap(1,'VCC',10,13,32,74,'10u')
    if node:
        add('U1','SO14','ATTINY84A-SSU','ATtiny84A','VCC STATUS ALERT RESET PB2 AUX SDA MISO SCL CLK DOUT DIN CS GND',22,26,107,158,'VCC PB0 PB1 RESET PB2 PA7 PA6 PA5 PA4 PA3 PA2 PA1 PA0 GND')
        port('J3','VCC RESET SDA MISO SCL AUX GND',5,12,48,157)
        res(4,'VCC RESET',15,27,33,202,'10k')
        cap(1,'VCC',8.5,30,32,73,'10u')
        cap(5,'VCC',15.5,30,104,198)
        res(5,'STATUS LED_A',13,21,179,136,'1k')
        add('D1','LED','KT-0603R','RED','GND LED_A',10,22,179,158,'K A')
        port('J4','PB2 GND',15,4,181,191)
    if adc:
        cy=20 if node else 19;cx=43 if node else 18
        if not node:
            port('J1','VCC CS DIN DOUT CLK GND VCC',4,19,32,155)
            cap(1,'VCC',9,28,31,194,'10u')
        add('U5','SO16','MCP3008-I/SL','MCP3008','CH0 CH1 CH2 CH3 CH4 CH5 CH6 CH7 GND CS DIN DOUT CLK GND VCC VCC',cx,cy,264,158,'CH0 CH1 CH2 CH3 CH4 CH5 CH6 CH7 DGND CS DIN DOUT CLK AGND VREF VDD',180)
        cap(6,'VCC',cx-2,cy-7,218,204)
        cap(7,'VCC',cx-6,cy-4,274,204)
        res(6,'VCC CS',cx-6,cy+6,346,179,'10k')
        for i in range(8):
            y=cy+(i-3.5)*3.75
            px=34+(i%4)*84;py=225+(i//4)*20
            res(i+10,'CH%d A%d'%(i,i),cx+13,y,px,py,'1k')
            cap(i+10,'CH%d'%i,cx+8,y,px+42,py,'10n')
        for i in range(2):
            port('J'+str(i+5),' '.join('A'+str(j) for j in reversed(range(4*i,4*i+4))),w-4,cy+(-7.5 if i==0 else 7.5),368,146-i*38)
        port('J7','GND GND',w-20 if node else 18,cy+17 if node else 35,365,203)
    need(len(parts)==len(place),'DUP_REF')
    return dict(name=case,width=w,height=h,source='S84',parts=parts,keepouts=[],sheet=sheet),place
def route(case,layers,exe):
    need(layers in (4,6),'LAYER_COUNT')
    b,loc=design(case);ps=pads(b,loc)
    inp=[f"{b['width']} {b['height']} {2 if layers==4 else 3} {len(ps)}"]
    for p in ps.values():
        x,y=p['center'];r=p['rect']
        inp.append(f"{p['net']} {x} {y} {r['x2']-r['x1']} {r['y2']-r['y1']}")
    raw=subprocess.run([str(exe)],input='\n'.join(inp)+'\n',text=True,stdout=subprocess.PIPE,check=True,timeout=60)
    vias=[];traces=[]
    for row in raw.stdout.splitlines():
        kind,n,*q=row.split()
        if kind=='V':vias.append(dict(net=n,at=[int(a)/8 for a in q]))
        else:
            l,u,v,x,y=map(int,q)
            lev=0 if l==0 else 2 if l==1 and layers==6 else 1
            traces.append(dict(net=n,layer=lev,width=.25 if n in ('VCC','GND') else .2,points=[[u/8,v/8],[x/8,y/8]]))
    d=dict(board=b,pads=ps,traces=traces,vias=vias,layers=layers,viaSize=.86,hole=.52,placement=loc,release=False)
    d['labels']=fast_labels(d)
    return d
if __name__=='__main__':
    from collections import Counter
    for c in ['BUS','ADC','NODE']:
        for l in (4,6):
            d=route(c,l,Path('router').resolve())
            save(Path(f'{c}{l}.json'),d)
            print(c,l,len(d['board']['parts']),len(d['pads']),len(d['vias']),Counter(t['layer'] for t in d['traces']),flush=True)
