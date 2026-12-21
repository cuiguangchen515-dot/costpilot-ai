"""Bounded requirement compiler. No saved projects, placements or prior copper as inputs."""
import json,math,hashlib,sys,itertools
from pathlib import Path
HERE=Path(__file__).resolve().parent
def read(f):return json.loads(Path(f).read_bytes())
def save(f,data):Path(f).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def need(expr,code):
    if not expr:raise ValueError(code)
lands=read(HERE/'lands.json')
specs=read(HERE/'requirements.json')
R={270:('RC0603FR-07270RL','C137754'),10000:('RC0603FR-0710KP','C859094'),68000:('0603WAF6802T5E','C23231'),91000:('RC0603FR-0791KL','C137671')}
C={10:('0603B103K500NT','C57112'),15:('GRM188R72A153MAC4D','C6261804'),100:('100nF X7R 16V','UNBOUND'),6800:('C2012X5R1A685K085AB','C3908399'),10000:('CL21A106KAYNNNE','C15850')}
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
def generate(q):
    n=q['id']
    ref=next((s for s in specs if s['id']==n),None)
    need(ref and ref.keys()==q.keys(),'UNSUPPORTED_REQUEST')
    for k,x in ref.items():
        if not isinstance(x,str):need(type(q[k]) in (float,int) and math.isfinite(q[k]) and q[k]>0,'BAD_NUMBER')
        else:need(q[k]==x,'UNSUPPORTED_MODE')
    w,h=q['width'],q['height'];cx=w/2;cy=h/2
    need(ref['width']-1<=w<=48 and ref['height']-1<=h<=36,'BOARD_SIZE')
    parts=[];links=[];metrics={};v=q.get('vin')
    def part(r,pkg,nets,names,model,value,x,y,grp,lock=False,angle=0,edge=None):
        pads=[];names=names.split();nets=nets.split()
        need(len(lands[pkg]['pads'])==len(nets)==len(names),'PIN_COUNT')
        for i,u,z,a,b in lands[pkg]['pads']:
            pads.append(dict(id=str(i),name=names[i-1],net=nets[i-1],x=u,y=z,w=a,h=b,oval=False))
        bw=max(2*abs(p['x'])+p['w'] for p in pads)
        bh=max(2*abs(p['y'])+p['h'] for p in pads)
        if pkg.startswith('J'):bh=len(pads)*2.54
        if pkg in ('SO14','SO8','SOT5','LDO'):bh=max(bh,dict(SO14=8.75,SO8=5,SOT5=3.1,LDO=6.96)[pkg])
        name='SOT-223-S7' if pkg=='LDO' else 'S7_'+pkg
        p=dict(ref=r,mpn=model[0],supplier=model[1],footprint=name,group=grp,pkg=pkg,value=value,
               w=round(bw+.12,5),h=round(bh+.12,5),pads=pads,pose=dict(x=x,y=y,angle=angle),locked=lock)
        if edge:p['edge']=edge
        parts.append(p)
    def port(r,nets,right=False):
        size=len(nets.split())
        part(r,'J'+str(size),nets,nets,('Header_1x0'+str(size)+'_SMD_2.54','UNBOUND'),'1x0'+str(size),w-4.5 if right else 4.5,cy,'接口',True,0,'right' if right else 'left')
    def res(i,m,nets,x,y,g):
        part('R'+str(i),'R',nets,'1 2',R[m],str(m//1000)+'k' if m>=1000 else str(m),x,y,g)
    def cap(i,m,nets,x,y,g):
        part('C'+str(i),'C8' if m>=1000 else 'C',nets,'1 2',C[m],('%g'%(m/1000)+'u' if m>=1000 else str(m)+'n'),x,y,g)
    def calc(label,target,choices,unit,tol=.03):
        value,*items=min(choices,key=lambda x:abs(x[0]-target))
        need(abs(value/target-1)<=tol,'TARGET_OUT_OF_CATALOG')
        metrics.update(metric=label,target=target,result=round(value,7),unit=unit)
        return items
    if n=='RC':
        r,c=calc('截止频率',q['hz'],[(1/(2*math.pi*r*c*1e-9),r,c) for r in R for c in (10,15,100)],'Hz')
        port('J1','IN GND');res(1,r,'IN OUT',cx,cy+2,'低通');cap(1,c,'OUT GND',cx,cy-2,'低通');port('J2','OUT GND',True)
        links=[['R1.2','C1.1']]
    elif n=='LDO':
        need(v==3.3 and q['vout']==1.8 and q['mA']<=50,'UNQUALIFIED_LDO')
        metrics=dict(metric='理想压差损耗',result=round((v-q['vout'])*q['mA'],4),unit='mW')
        port('J1','VIN GND')
        part('U1','LDO','GND VOUT VIN VOUT','GND OUT IN TAB',('TLV1117LV18DCYR','C80105'),'1.8V',cx,cy,'稳压',True)
        cap(1,10000,'VIN GND',cx-6,cy-2,'输入');cap(2,10000,'VOUT GND',cx+6,cy,'输出');port('J2','VOUT GND',True)
        links=[['U1.3','C1.1'],['U1.4','C2.1']]
    elif n=='TIMER':
        need(v==5,'TIMER_SUPPLY')
        a,b=calc('理想振荡频率',q['hz'],[(1/(math.log(2)*(a+2*b)*6.8e-6),a,b) for a,b in itertools.product([10000,68000,91000],repeat=2)],'Hz')
        metrics['duty']=round((a+b)/(a+2*b),5)
        port('J1','5V GND')
        part('U1','SO8','GND TIM OUT 5V CTRL TIM DIS 5V','GND TRIG OUT RESET CTRL THR DIS VCC',('NE555','C504549'),'NE555',cx,cy,'计时',True)
        res(1,a,'5V DIS',cx+5,cy+5,'计时');res(2,b,'DIS TIM',cx+5,cy,'计时')
        cap(1,6800,'TIM GND',cx-6,cy,'计时');cap(2,10,'CTRL GND',cx+5,cy-5,'控制')
        cap(3,100,'5V GND',cx,cy+5,'去耦');port('J2','OUT GND',True)
        links=[['U1.8','C3.1'],['U1.5','C2.1'],['U1.6','C1.1']]
    elif n=='AMP':
        need(v==3.3,'AMP_SUPPLY')
        r,g=calc('闭环增益',q['gain'],[(1+r/g,r,g) for r,g in itertools.product([10000,68000,91000],repeat=2)],'V/V')
        need(q['signal']*(1+r/g)<v-.3,'OUTPUT_HEADROOM')
        metrics['output']=q['signal']*(1+r/g)
        port('J1','VCC IN GND')
        part('U1','SOT5','OUT GND IN FB VCC','OUT V- IN+ IN- V+',('TLV9061IDBVR-TUDI','C56395567'),'TLV9061',cx,cy,'放大',True)
        res(1,r,'OUT FB',cx+4,cy,'反馈');res(2,g,'FB GND',cx,cy-4,'反馈')
        cap(1,100,'VCC GND',cx,cy+4,'去耦');port('J2','OUT GND',True)
        links=[['U1.5','C1.1'],['U1.4','R1.2'],['U1.4','R2.1']]
    elif n=='LED':
        need(v in (3.3,5) and 1.7<=q['vf']<=2.2 and q['mA']<=8,'LED_BOUNDS')
        r,=calc('标称支路电流',q['mA'],[(1000*(v-q['vf'])/r,r) for r in R],'mA',.05)
        port('J1','VIN GND');res(1,r,'VIN ANODE',cx,cy,'限流')
        # KiCad LED pad 1 is cathode. Stage 3 JLC device uses the opposite pin numbering.
        part('D1','LED','GND ANODE','K A',('KT-0603R','C2286'),'RED',w-3,cy,'指示',False,180,'right')
        links=[['R1.2','D1.2']]
    elif n=='MCU':
        need(v in (3.3,5),'MCU_SUPPLY')
        metrics=dict(metric='引出引脚',result=14,unit='pins')
        port('J1','VCC PB0 PB1 RESET PB2 PA7 MOSI')
        nets='VCC PB0 PB1 RESET PB2 PA7 MOSI MISO SCK PA3 PA2 PA1 PA0 GND'
        part('U1','SO14',nets,'VCC PB0 PB1 PB3_RESET PB2 PA7 PA6_MOSI PA5_MISO PA4_SCK PA3 PA2 PA1 PA0 GND',('ATTINY84A-SSU','UNBOUND'),'ATtiny84A',cx,cy,'核心',True)
        cap(1,100,'VCC GND',cx-3,cy+6,'去耦');res(1,10000,'VCC RESET',cx-7,cy,'复位')
        port('J2','GND PA0 PA1 PA2 PA3 SCK MISO',True)
        links=[['U1.1','C1.1'],['U1.14','C1.2'],['U1.4','R1.2']]
    return dict(name=n,width=w,height=h,source='S7_NEW',request=q,metrics=metrics,hashes=[digest(q),digest(lands)],parts=parts,links=links,keepouts=[])
if __name__=='__main__':
    save(sys.argv[1],[generate(q) for q in specs])
