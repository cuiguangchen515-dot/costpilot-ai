"""Aosong AHT20 A5, calibrated-device transaction model. No device IO."""
from math import hypot, isfinite
from intake_files import need

ADDRESS=0x38
TRIGGER=bytes.fromhex('ac3300')
SCALE=1<<20

def crc8(data):
    crc=255
    for octet in data:
        crc ^= octet
        for _ in range(8):
            crc=((crc<<1)^(0x31 if crc&128 else 0))&255
    return crc

class Sensor:
    def __init__(self,temp,rh,calibrated=True):
        need(isfinite(temp) and isfinite(rh) and -40<=temp<=85 and 0<=rh<=100,'AHT20_RANGE')
        self.raw_h=min(SCALE-1,round(rh*SCALE/100))
        self.raw_t=round((temp+50)*SCALE/200)
        self.flags=0x18 if calibrated else 0
        self.now=0
        self.checked_at=None
        self.ready_at=None

    def step(self,address,ms):
        need(address==ADDRESS,'AHT20_NACK')
        need(type(ms)==int and ms>=self.now and ms>=100,'AHT20_TIME')
        self.now=ms

    def status(self,address,ms):
        self.step(address,ms)
        if self.checked_at is None:
            self.checked_at=ms
        return self.flags | (128 if self.ready_at is not None and ms<self.ready_at else 0)

    def write(self,address,ms,data):
        self.step(address,ms)
        need(self.checked_at is not None and ms-self.checked_at>=10,'AHT20_INIT_WAIT')
        need(self.flags&0x18==0x18,'AHT20_INIT_REQUIRED')
        need(data==TRIGGER,'AHT20_COMMAND')
        need(self.ready_at is None or ms>=self.ready_at,'AHT20_BUSY')
        self.ready_at=ms+80

    def read(self,address,ms):
        status=self.status(address,ms)
        need(self.ready_at is not None,'AHT20_NO_SAMPLE')
        need(not status&128,'AHT20_BUSY')
        payload=bytes([status])+((self.raw_h<<20)|self.raw_t).to_bytes(5,'big')
        return payload+bytes([crc8(payload)])

def decode(frame):
    need(isinstance(frame,bytes) and len(frame)==7,'AHT20_LENGTH')
    need(crc8(frame[:6])==frame[6],'AHT20_CRC')
    need(frame[0]&0x98==0x18,'AHT20_STATUS')
    h=(frame[1]<<12)|(frame[2]<<4)|(frame[3]>>4)
    t=((frame[3]&15)<<16)|(frame[4]<<8)|frame[5]
    return (200*t/SCALE-50,100*h/SCALE)

def exercise(temp=25,rh=50):
    device=Sensor(temp,rh)
    first=device.status(ADDRESS,100)
    device.write(ADDRESS,110,TRIGGER)
    busy=device.status(ADDRESS,189)
    frame=device.read(ADDRESS,191)
    tc,h=decode(frame)
    need(first==0x18 and busy==0x98 and abs(tc-temp)<=.0002 and abs(h-rh)<=.0001,'AHT20_VECTOR')
    return dict(inputC=temp,inputRH=rh,decodedC=round(tc,5),decodedRH=round(h,5),
                frame=frame.hex(' '),crc8=frame[-1],busy=busy)

def accuracy_vector(bias_c,bias_rh):
    """Inject a known offset before encoding. A typical envelope, not a pass bin."""
    row=exercise(25+bias_c,50+bias_rh)
    t,h=decode(bytes.fromhex(row['frame']))
    need(abs(t-25)<=.3+100/SCALE and abs(h-50)<=2+50/SCALE,'AHT20_REFERENCE_BAND')
    return dict(biasC=bias_c,biasRH=bias_rh,decodedC=row['decodedC'],
                decodedRH=row['decodedRH'],frame=row['frame'])

def accuracy_sweep():
    return dict(scope='TYPICAL_ERROR_INJECTION',siliconVerified=False,
                referenceC=25,referenceRH=50,supplyV=3.3,condensing=False,
                typicalC=.3,typicalRH=2,quantizationBits=20,
                cases=[accuracy_vector(t,h) for t in (-.3,0,.3) for h in (-2,0,2)])

def dynamic_step(temp0,rh0,temp1,rh1,seconds,tau_c):
    """Equivalent first-order temperature and moisture response, A5 p.2.
    tau_c is an explicitly selected scenario, not a fitted die constant.
    """
    from math import expm1
    numbers=(temp0,rh0,temp1,rh1,seconds,tau_c)
    need(all(type(x) in (int,float) and -1e8<=x<=1e8 and isfinite(x) for x in numbers)
         and 0<=seconds and 5<=tau_c<=30,'AHT20_STEP')
    Sensor(temp0,rh0)
    Sensor(temp1,rh1)
    t=temp0+(temp1-temp0)*(-expm1(-seconds/tau_c))
    h=rh0+(rh1-rh0)*(-expm1(-seconds/8))
    vector=exercise(t,h)
    return dict(elapsedS=seconds,tauCSeconds=tau_c,temperature=vector['decodedC'],
                rh=vector['decodedRH'],frame=vector['frame'])

def transient():
    # Single-variable steps; humidity spec is given at 25 C and 1 m/s.
    moisture=[dynamic_step(25,30,25,70,s,5) for s in (0,2,8,16,40)]
    thermal=[dynamic_step(20,50,30,50,s,tau) for tau in (5,30) for s in (0,5,30,150)]
    need(abs(moisture[2]['rh']-55.28482)<.001 and
         all(abs(thermal[i]['temperature']-26.32121)<.001 for i in (1,6)),
         'AHT20_DYNAMIC_DRIFT')
    return dict(model='A5_FIRST_ORDER',humidity=moisture,thermal=thermal,
                humidityTauSeconds=8,scope='EQUIVALENT_ONLY',siliconVerified=False)

def keepout(board,part):
    """Clip tracks including width to the package. Allow only own top pad corridors."""
    cx,cy=part['x'],part['y']
    swap=part['angle']%180!=0
    def local(x,y):
        dx,dy=x-cx,y-cy
        return (dy,dx) if swap else (dx,dy)
    pads=[(local(p['x'],p['y']),p['net']) for p in board['pads']
          if p['ref']==part['ref'] and p['net']]
    for hole in board['vias']:
        dx,dy=local(hole['x'],hole['y'])
        need(hypot(max(abs(dx)-1.5,0),max(abs(dy)-1.5,0))>.42,'AHT20_UNDER_VIA')
    count=0
    for line in board['tracks']:
        x,y=local(line['x'],line['y'])
        u,v=local(line['u'],line['v'])
        edge=1.5+line['width']/2
        lo,hi=0.,1.
        for a,b in ((x,u),(y,v)):
            if abs(a-b)<1e-10:
                if abs(a)>edge:lo=2
            else:
                first,last=sorted(((-edge-a)/(b-a),(edge-a)/(b-a)))
                lo=max(lo,first)
                hi=min(hi,last)
        if hi<lo:continue
        def legal(px,py):
            return all((x+(u-x)*t)*(1 if px>0 else -1)>=abs(px)-.07 and
                       abs(y+(v-y)*t-py)<=.071 for t in (lo,hi))
        need(line['layer']==1 and any(net==line['net'] and legal(px,py)
             for (px,py),net in pads),'AHT20_UNDER_TRACK')
        count+=1
    return dict(status='CLEAR',outwardSegments=count,underVias=0,scope='TRACKS_VIAS_ONLY')

def assess(board):
    # Accept only this exact sensor; -F and other variants have separate contracts.
    target=[a for a in board['parts'] if a['value']=='AHT20']
    if not target:
        return None
    rows=[]
    for a in target:
        nets=a['map']
        need(a['package']=='GEN_AHT20' and not nets['1'] and not nets['6']
             and len({nets[str(i)] for i in range(2,6)})==4,'AHT20_PINMAP')
        vdd,scl,sda,gnd=(nets[str(i)] for i in range(2,6))
        need(scl.upper()!='SDA' and sda.upper()!='SCL' and vdd.upper()!='GND','AHT20_PINMAP')
        def across(kind,v,n1,n2):
            return [b['ref'] for b in board['parts'] if b['ref'].startswith(kind) and
                    b['value'] in v and len(b['map'])==2 and set(b['map'].values())=={n1,n2}]
        caps=across('C',('10u','10uF','10µF','TCC0805X5R106K100FT'),vdd,gnd)
        pullups=[across('R',('4.7k','4700','4700R','RS-03K4701FT'),vdd,n) for n in (scl,sda)]
        origin=next(p for p in board['pads'] if p['ref']==a['ref'] and str(p['num'])=='2')
        near=min(((hypot(p['x']-origin['x'],p['y']-origin['y']),p['ref'])
                  for p in board['pads'] if p['ref'] in caps and p['net']==vdd),default=None)
        issues=[]
        if not near:issues.append('缺少同电源网络 10 µF 去耦')
        elif near[0]>6:issues.append('去耦距离超过项目复核阈值 6 mm')
        if not all(len(r)==1 for r in pullups):issues.append('请检查两路 4.7 kΩ 上拉')
        if (vdd,scl,sda,gnd) not in (('V33','SCL','SDA','GND'),('3V3','SCL','SDA','GND')):
            issues.append('请人工确认供电和总线网络映射')
        clearance=keepout(board,a) if 'tracks' in board and 'vias' in board else None
        rows.append(dict(ref=a['ref'],clearance=clearance,cap=near[1] if near else None,
                         distanceMm=round(near[0],3) if near else None,pullups=pullups,issues=issues))
    return dict(profile='AHT20 A5',address='0x38',scope='CALIBRATED_BEHAVIOR_ONLY',
                protocol='PASS',accuracy=accuracy_sweep(),transient=transient(),hardware='REVIEW' if any(r['issues'] for r in rows) else 'NOMINAL_ONLY',
                timelineMs=[100,110,189,191],trigger='ac 33 00',devices=rows,
                vectors=[exercise(t,h) for t,h in ((-40,0),(0,33.25),(25,50),(42.375,76.5),(85,100))],
                release=False)
