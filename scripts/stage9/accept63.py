"""CP63 acceptance on real local service payloads. No simulated native result."""
from pathlib import Path
import sys,base64,json,zipfile,io
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import mcu63 as a
import studio

def rpc(action,**kw):
    raw=json.dumps(dict(op='mcu63',action=action,**kw)).encode()
    assert len(raw)<1080000
    res=studio.handle_reopen(raw)
    assert res['release'] is False
    return res

def blocked(res,reason):
    assert res['status']=='BLOCKED' and res['reason']==reason and 'project' not in res,(reason,res.get('reason'))

def mutation_tests():
    src=a.compose('LED')
    for case in ('pad','hole','ring','padVia','footprint','pin','trace','sheet','net','part','selector','via'):
        d=deepcopy(src)
        pc=a.c.bridge.pcb_of(d)
        sch=a.c.page(d)
        via=a.items(pc,'VIA')[0][1]
        uid=next(i for i,_ in a.items(sch,'COMPONENT') if a.c.children(sch,i).get('Designator')=='U1')
        sym=d['SYMBOL',a.c.children(sch,uid)['Symbol']]
        fp=d['FOOTPRINT',a.c.attrs(pc)['U1'][1]['Footprint']]
        if case=='pad':a.items(pc,'PAD_NET')[0][1]['padNet']='SCL'
        if case=='hole':via.update(holeDiameter=a.b.mil(.3),viaDiameter=a.b.mil(.65))
        if case=='ring':via.update(viaDiameter=a.b.mil(.7))
        if case=='padVia':
            target=next(v for k,v in a.items(pc,'VIA') if abs(v['centerY']*.0254+21.07)<.01)
            target.update(centerX=a.b.mil(7.5))
        if case=='footprint':a.items(fp,'PAD')[0][1]['centerX']+=1
        if case=='pin':next(v for k,v in a.items(sym,'ATTR') if v['key']=='Pin Name')['value']='SWAP'
        if case=='trace':a.items(pc,'LINE')[0][1]['startX']+=5
        if case=='sheet':a.items(sch,'LINE')[0][1]['endY']+=3
        if case=='net':next(v for k,v in a.items(sch,'ATTR') if v['key']=='NET')['value']='STALE'
        if case=='part':next(v for k,v in a.items(pc,'ATTR') if v['key']=='Supplier')['value']='BAD'
        if case=='selector':pc.remove(next(row for row in pc if row[0]=='RULE_SELECTOR'))
        if case=='via':pc.remove(next(row for row in pc if row[0]=='VIA'))
        try:a.audit_links(d,'LED')
        except ValueError as exc:
            if case=='padVia':assert str(exc)=='VIA_PAD J1.2'
        else:raise AssertionError(case)

def tests(out=None):
    req=dict(before=None,text='生成 ADC 采样板',boards=100)
    for cmd,lead in [('PA2 同时接 ADC 和 LED',3),('PC4 接 LED',7),('PA1 接 LED',1),
                     ('PD4 接 LED',8),('SWIO 改为 LED',7),('PC1 接 LED',5),('PC2 接 LED',6)]:
        blocked(rpc('preview',**dict(req,text=cmd)),'PIN_CONFLICT_'+str(lead))
    for invalid in (True,0,10001,1.5,'100'):
        blocked(rpc('preview',**dict(req,boards=invalid)),'COUNT')
    blocked(rpc('preview',**dict(req,text='生成 ADC 采样板并接 5V')),'MCU_TEXT')
    blocked(rpc('preview',**req,debug=True),'FIELDS')
    p=rpc('preview',**req)
    assert p['status']=='PREVIEW' and 'project' not in p
    blocked(rpc('confirm',**dict(req,boards=99),ticket=p['ticket']),'STALE')
    g=rpc('confirm',**req,ticket=p['ticket'])
    x=g['project']
    assert x['file']=='CP63_MCU_ADC.epro2' and x['proof']['labels']==50
    assert a.contract('ADC')=={k+'.'+str(n):v for k,nets in {
        'U1':'UART_RX GND ADC_IN V33 SDA SCL SWIO UART_TX','C1':'V33 GND','C2':'V33 GND',
        'J1':'V33 GND','J2':'UART_RX UART_TX','J3':'SWIO GND','J4':'SCL SDA',
        'R1':'V33 SCL','R2':'SDA V33','J5':'ADC_IN GND'}.items() for n,v in enumerate(nets.split(),1)}
    assert x['rows'][0]['supplier']=='C5346354' and x['rows'][0]['model']=='CH32V003J4M6'
    print('S61 MATCH | 8 leads, SWIO, UART, I2C, ADC, power and 7 conflicts',flush=True)
    mutation_tests()
    print('S62 MATCH | 12 mutations blocked incl. same-net via/pad overlap, I/O and copper',flush=True)
    req2=dict(req,before=x['archive'],text='PA2 改为状态灯')
    blocked(rpc('preview',**dict(req,before=x['archive'])),'MCU_SAME')
    h=rpc('preview',**req2)
    assert h['info']['pinChanges']==[dict(lead=3,previous='ADC_IN',target='LED_IO')]
    assert h['info']['removed']==['J5'] and h['info']['added']==['D1','R3']
    blocked(rpc('confirm',**req2,ticket=p['ticket']),'STALE')
    blocked(rpc('confirm',**dict(req2,before=None),ticket=h['ticket']),'STALE')
    z=rpc('confirm',**req2,ticket=h['ticket'])
    y=z['project']
    assert y['file']=='CP63_MCU_LED.epro2' and y['proof']['labels']==53
    assert a.contract('LED')=={**{k:v for k,v in a.contract('ADC').items() if not k.startswith('J5.')},
        'U1.3':'LED_IO','R3.1':'LED_A','R3.2':'LED_IO','D1.1':'GND','D1.2':'LED_A'}
    assert x['geometry']!=y['geometry'] and x['diagram']!=y['diagram']
    for obj,parts,pins,nets,cost,gaps in [(x,10,26,8,97000,4),(y,11,28,9,85300,5)]:
        assert obj['counts']==dict(parts=parts,pins=pins,nets=nets,tracks=46,vias=8,pours=2,channels=parts)
        assert len(obj['geometry']['pads'])==pins and obj['proof']['minBoxGapMM']>=.18
        assert obj['nativeStatus']=='NOT_RUN' and obj['release'] is False
        q=obj['quote']
        assert q['boardQuote']=='INCOMPLETE' and q['pricedSubtotal']==cost and len(q['missing'])==gaps
        assert q['verifiedSavings'] is None and q['fullTotal'] is None and q['allowPurchase'] is False
    reopened=rpc('open',archive=y['archive'],boards=100)
    assert reopened['project']==y
    other=rpc('open',archive=y['archive'],boards=200)
    assert other['project']['sha256']==y['sha256'] and other['project']['quote']['boards']==200
    rev=dict(req,before=y['archive'],text='PA2 改为 ADC 输入')
    back=rpc('preview',**rev)
    assert rpc('confirm',**rev,ticket=back['ticket'])['project']==x
    buf=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(y['archive']))) as real,zipfile.ZipFile(buf,'w',8) as changed:
        for k in real.namelist():changed.writestr(k,real.read(k).replace(b'LED_IO',b'WRONG'))
    blocked(rpc('open',archive=base64.b64encode(buf.getvalue()).decode(),boards=100),'MCU_BLOCKED')
    blocked(rpc('open',archive='broken',boards=100),'MCU_BLOCKED')
    print('S63 MATCH | ADC to LED and back, export, reprice, stale tickets and drift. Native pending. release=false',flush=True)
    if out:
        out.mkdir(parents=True,exist_ok=True)
        for t in (g,z):
            f=out/t['project']['file']
            f.write_bytes(base64.b64decode(t['project']['archive']))
            (out/(f.name+'.json')).write_bytes(json.dumps(t['receipt'],ensure_ascii=False,indent=2).encode())
        (out/'fixture63.json').write_bytes(json.dumps(dict(p=p,g=g,h=h,z=z,reopened=reopened,other=other)).encode())

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else None)
