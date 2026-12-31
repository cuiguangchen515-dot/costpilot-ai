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
        rows.append(dict(ref=a['ref'],cap=near[1] if near else None,
                         distanceMm=round(near[0],3) if near else None,pullups=pullups,issues=issues))
    return dict(profile='AHT20 A5',address='0x38',scope='CALIBRATED_BEHAVIOR_ONLY',
                protocol='PASS',hardware='REVIEW' if any(r['issues'] for r in rows) else 'NOMINAL_ONLY',
                timelineMs=[100,110,189,191],trigger='ac 33 00',devices=rows,
                vectors=[exercise(t,h) for t,h in ((-40,0),(0,33.25),(25,50),(42.375,76.5),(85,100))],
                release=False)
