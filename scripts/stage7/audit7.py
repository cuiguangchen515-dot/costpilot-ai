"""Portable verifier for S7.1 fixtures. Does not execute any PCB or EDA files."""
from pathlib import Path
import sys,json,hashlib,csv,math,copy,xml.etree.ElementTree as ET
if (Path(__file__).parent.parent/'stage56/verify.py').exists():sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'stage56'))
from verify import cross,read,sha,check
# Independent acceptance fixtures in pin order, including connector terminals.
contract={
'RC':{'J1':'IN GND','C1':'OUT GND','R1':'IN OUT','J2':'OUT GND'},
'LDO':{'U1':'GND VOUT VIN VOUT','J1':'VIN GND','J2':'VOUT GND','C1':'VIN GND','C2':'VOUT GND'},
'TIMER':{'U1':'GND TIM OUT 5V CTRL TIM DIS 5V','J1':'5V GND','J2':'OUT GND','C3':'5V GND','R1':'5V DIS','R2':'DIS TIM','C1':'TIM GND','C2':'CTRL GND'},
'AMP':{'U1':'OUT GND IN FB VCC','J1':'VCC IN GND','J2':'OUT GND','R1':'OUT FB','R2':'FB GND','C1':'VCC GND'},
'LED':{'J1':'VIN GND','D1':'GND ANODE','R1':'VIN ANODE'},
'MCU':{'U1':'VCC PB0 PB1 RESET PB2 PA7 MOSI MISO SCK PA3 PA2 PA1 PA0 GND','J1':'VCC PB0 PB1 RESET PB2 PA7 MOSI','J2':'GND PA0 PA1 PA2 PA3 SCK MISO','C1':'VCC GND','R1':'VCC RESET'}}
faults={'RC':('C1.1','IN'),'LDO':('U1.4','VIN'),'TIMER':('U1.4','GND'),'AMP':('U1.4','IN'),'LED':('D1.1','ANODE'),'MCU':('U1.14','VCC')}
def pins(n):return {r+'.'+str(i):k for r,s in contract[n].items() for i,k in enumerate(s.split(),1)}
def assert_net(n,got):
    golden=pins(n)
    diff=sorted(k for k in set(got)|set(golden) if got.get(k)!=golden.get(k))
    check(not diff,n+'_PIN_MISMATCH '+','.join(diff))
def counterexample(n,got):
    k,v=faults[n];wrong={**got,k:v}
    if n=='LED':wrong['D1.2']='GND'
    try:assert_net(n,wrong)
    except ValueError as err:
        check(k in str(err),'WRONG_GUARD')
        return str(err)
    raise ValueError('ESCAPED '+n)
def case(folder):
    name=folder.name
    d=read(folder/'routes.json');b=d['board']
    check(b['name']==name and b['source']=='S7_NEW' and d['name']==name,'WRONG_CASE')
    for f in ['drc','reopen']:
        check(read(folder/(f+'.json')).get('schematic_parity')==[],'PARITY')
    erc=read(folder/'erc.json')
    check({'error','warning'}<=set(erc['included_severities']) and erc['sheets'] and all(s['violations']==[] for s in erc['sheets']),'ERC')
    assert_net(name,{k:v['net'] for k,v in d['pads'].items()})
    assert_net(name,{p['ref']+'.'+v['id']:v['net'] for p in b['parts'] for v in p['pads']})
    root=ET.parse(folder/'nets.xml');got={}
    for v in root.findall('./nets/net'):
        for nd in v.findall('node'):
            k=nd.attrib['ref']+'.'+nd.attrib['pin']
            check(k not in got,'DUPLICATE_NODE')
            got[k]=v.attrib['name']
    assert_net(name,got)
    bad=counterexample(name,got)
    actual={p.attrib['ref']:p.findtext('value') for p in root.findall('./components/comp')}
    check(actual=={p['ref']:p['mpn'] for p in b['parts']},'SCH_VALUES')
    stats=cross(folder,b)
    lengths=[]
    for a,c in b['links']:
        x,y=d['pads'][a],d['pads'][c]
        check(x['net']==y['net'],'LINK_NET')
        lengths.append([a,c,round(math.dist(x['center'],y['center']),3)])
    return dict(stats,erc=0,parity=0,links=lengths,rejected=bad,unbound=[p['ref'] for p in b['parts'] if p['supplier']=='UNBOUND'],
                native='NOT_RUN',models3D='NOT_RUN',allegro='NOT_RUN')
def run(folder):
    files=read(folder/'manifest.json')
    check(files=={p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file() and p!=folder/'manifest.json'},'FILE_DIGEST_OR_SET')
    report=[case(folder/n) for n in contract]
    return dict(status='OFFLINE_FIXTURES_MATCH',cases=report,negative=len(report),release=False)
if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])),indent=2))
