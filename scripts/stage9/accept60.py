"""Active board integration checks using only local pinned templates."""
import sys,json,hashlib,base64
from pathlib import Path
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain')]
import active60 as a
import studio


def rpc(action,**kw):
    payload=json.dumps(dict(op='active60',action=action,**kw)).encode()
    assert len(payload)<1080000
    d=studio.handle_reopen(payload)
    assert d['release'] is False
    return d


def block(v):
    assert v['status']=='BLOCKED' and 'project' not in v


def tests(out=None):
    req=dict(before=None,text='标准增益两倍',boards=100)
    block(rpc('preview',**dict(req,text='增益改成两倍，去掉稳压')))
    block(rpc('preview',**dict(req,boards=True)))
    block(rpc('open',archive='bad',boards=100))
    p=rpc('preview',**req)
    assert p['status']=='PREVIEW' and 'project' not in p
    block(rpc('confirm',**dict(req,boards=99),ticket=p['ticket']))
    g=rpc('confirm',**req,ticket=p['ticket'])
    x=g['project']
    assert x['file']=='CP60_SIGNAL_R1_G2.epro2'
    assert x['counts']==dict(parts=25,pins=55,nets=15,tracks=89,vias=19,pours=2,channels=25)
    assert x['proof']['minBoxGapMM']>=.18 and x['proof']['labels']==85
    assert len(x['quote']['missing'])==6 and x['quote']['pricedSubtotal']==146400
    assert x['quote']['fullTotal'] is None and x['quote']['verifiedSavings'] is None
    assert {k:v for k,v in a.contract().items() if k.startswith(('U1.','U2.','Q1.'))}=={
      'U1.1':'GND','U1.2':'V33','U1.3':'VIN5','U2.1':'AMP','U2.2':'GND','U2.3':'LP','U2.4':'FB',
      'U2.5':'V33','Q1.1':'GATE','Q1.2':'GND','Q1.3':'SW'}
    print('S58 MATCH | power, amplifier, MOS, 25 BOM refs, pricing gaps, stale and bad requests',flush=True)
    doc=a.compose('G2')
    for test in ('broken','via','pad','wire','bad_bom','pin','hole','ring','orphan','rule'):
        d=deepcopy(doc)
        pc=a.c.bridge.pcb_of(d)
        sch=a.c.page(d)
        if test=='broken':a.items(pc,'LINE')[0][1]['startX']+=1
        if test=='hole':a.items(pc,'VIA')[0][1].update(holeDiameter=a.b.mil(.3),viaDiameter=a.b.mil(.65))
        if test=='ring':a.items(pc,'VIA')[0][1].update(viaDiameter=a.b.mil(.7))
        if test=='orphan':pc.remove(next(t for t in pc if t[0]=='RULE_SELECTOR'))
        if test=='rule':next(v for k,v in a.items(pc,'RULE') if 'viaSize' in k)['ruleContext']['minInner']=11
        if test=='via':a.items(pc,'VIA')[0][1]['centerX']+=1
        if test=='pad':a.items(pc,'PAD_NET')[0][1]['padNet']='GND'
        if test=='wire':a.items(sch,'LINE')[0][1]['startX']+=10
        if test=='bad_bom':next(v for k,v in a.items(pc,'ATTR') if v['key']=='Supplier')['value']='WRONG'
        if test=='pin':
            sym=next(a.c.children(sch,k)['Symbol'] for k,z in a.items(sch,'COMPONENT') if a.c.children(sch,k).get('Designator')=='U2')
            next(v for k,v in a.items(d['SYMBOL',sym],'ATTR') if v['key']=='Pin Name')['value']='BAD'
        try:a.audit_links(d,'G2')
        except ValueError:pass
        else:raise AssertionError(test)
    print('S59 MATCH | both layers, 55 pins, 15 connected nets, 89 tracks, 19 vias, 10 negative cases',flush=True)
    req2=dict(req,before=x['archive'],text='增益改成三倍')
    block(rpc('preview',**dict(req2,text='增益改成两倍')))
    h=rpc('preview',**req2)
    block(rpc('confirm',**req2,ticket=p['ticket']))
    z=rpc('confirm',**req2,ticket=h['ticket'])
    y=z['project']
    assert y['geometry']==x['geometry'] and h['info']['changed']==['R3']
    assert [(a['ref'],a['value'],b['value']) for a,b in zip(x['rows'],y['rows']) if a!=b]==[('R3','10k','20k')]
    assert h['info']['comparison']=='CIRCUIT_CHANGED'
    assert len(y['quote']['missing'])==7 and y['quote']['pricedSubtotal']==142800
    reopened=rpc('open',archive=y['archive'],boards=100)
    assert reopened['project']==y
    other=rpc('open',archive=y['archive'],boards=200)
    assert other['project']['sha256']==y['sha256'] and other['project']['quote']['boards']==200
    block(rpc('open',archive=y['archive'][:100],boards=100))
    assert y['nativeStatus']=='NOT_RUN' and y['quote']['boardQuote']=='INCOMPLETE'
    print('S60 MATCH | G2 to G3, R3 only, exact reopen, batch reprice, native checks pending, release=false',flush=True)
    if out:
        out.mkdir(parents=True,exist_ok=True)
        for t in (g,z):
            raw=base64.b64decode(t['project']['archive'])
            name=t['project']['file']
            (out/name).write_bytes(raw)
            (out/(name+'.json')).write_bytes(json.dumps(t['receipt'],ensure_ascii=False,indent=2).encode())
        (out/'fixture60.json').write_bytes(json.dumps(dict(p=p,g=g,h=h,z=z,reopened=reopened,other=other)).encode())


if __name__=='__main__':
    if not __debug__:raise SystemExit('Do not use -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else None)
