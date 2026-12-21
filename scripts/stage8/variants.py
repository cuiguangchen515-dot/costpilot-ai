"""S8 bounded assembly alternatives compiled from the same six requirements."""
from pathlib import Path
import sys,subprocess,json
HERE8=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE8.parent/'stage7'))
from generate import generate,specs,save,read,need,digest
from audit7 import contract,pins
tiers=['direct','standard','guard']
# Nexperia PESD5V0S1BA, two interchangeable terminals, SOD323. Land extents
# from KiCad Diode_SMD:D_SOD-323, simplified rectangular pads, mm.
landHash='03669ee95335b8ad49c3458e5262e7c2fd7ace6fe481bfd00f46b6f2f32abc8a'
def variant(n,tier):
    need(n in contract and tier in tiers,'UNKNOWN_OPTION')
    q=next(x for x in specs if x['id']==n)
    dw,dh={'direct':(-1,-1),'standard':(0,0),'guard':(4,2)}[tier]
    b=generate({**q,'width':q['width']+dw,'height':q['height']+dh})
    b['policy']=tier
    if tier=='direct':
        for p in b['parts']:
            if p['ref'].startswith('J'):p['dnp']=True
    if tier=='guard':
        line=pins(n)['J1.1']
        j=next(p for p in b['parts'] if p['ref']=='J1')
        x,y=j['pose']['x'],j['pose']['y']+j['h']/2+1.45
        p=dict(ref='TVS1',mpn='PESD5V0S1BA',supplier='UNBOUND',footprint='S8_SOD323',group='入口静电防护',pkg='SOD323',
            value='5V bidirectional',w=2.82,h=1.5,pose=dict(x=x,y=round(y,4),angle=0),locked=True,
            pads=[dict(id=str(i+1),name='IO'+str(i+1),net=net,x=u,y=0,w=.6,h=.45,oval=False) for i,(u,net) in enumerate([(-1.05,line),(1.05,'GND')])])
        b['parts'].append(p);b['links'].append(['J1.1','TVS1.1']);b['hashes'].append(landHash)
    verify(b,n,tier)
    return b
def verify(b,n,tier):
    want=pins(n)
    if tier=='guard':want.update({'TVS1.1':want['J1.1'],'TVS1.2':'GND'})
    got=[(p['ref']+'.'+a['id'],a['net']) for p in b['parts'] for a in p['pads']]
    need(sorted(got)==sorted(want.items()),'PAD_CONTRACT')
    expected=generate(next(q for q in specs if q['id']==n))
    need(b['metrics']==expected['metrics'] and b['name']==n and b['policy']==tier,'FUNCTION')
    need({k:v for k,v in b['request'].items() if k not in ('width','height')}=={k:v for k,v in expected['request'].items() if k not in ('width','height')},'TARGET')
    for p in b['parts']:
        r=p['ref']
        need(bool(p.get('dnp'))==(tier=='direct' and r.startswith('J')),'MUST_FIT '+r)
        if r=='TVS1':
            need(p['mpn']=='PESD5V0S1BA' and p['footprint']=='S8_SOD323' and p['locked'],'TVS')
        else:
            old=next(a for a in expected['parts'] if a['ref']==r)
            need(all(old[k]==p[k] for k in ['mpn','value','footprint','supplier','pads']),'CORE '+r)
def plans(root):
    root.mkdir(parents=True,exist_ok=False)
    for t in tiers:
        out=root/(t+'.json');save(out,[variant(n,t) for n in contract])
        subprocess.run(['node',str(HERE8.parent/'stage7/solve.cjs'),str(out),str(root/t)],check=True)
if __name__=='__main__':plans(Path(sys.argv[1]).resolve())
