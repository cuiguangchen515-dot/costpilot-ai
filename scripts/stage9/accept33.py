"""Offline by default. Explicit live mode performs exactly two preview requests on success."""
import hashlib,io,json,sys,zipfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import studio,mixed31 as m,market32 as market,flow33
from providers import DeepSeek

START='设计3.3V三路混合板，CH1一级低通，CH2二分压，CH3红灯，10k电阻用国巨'
QUAD='做3.3V四路混合板，CH1两级低通，CH2红灯，CH3一级低通，CH4二分压，10k电阻用厚声'
SWAP='10k电阻改用厚声'
EDIT='把CH1改成一级低通，CH2改为二分压，CH4改为红灯'
CASES=[('trio',START,SWAP,'FVL','FVL','Y','U'),('quad',QUAD,EDIT,'TLFV','FVFL','U','U')]


def api(**body):
    op=body.pop('op','mix33')
    method=studio.handle_reopen if op=='mix33_import' else studio.handle
    r=method(json.dumps(dict(op=op,**body),ensure_ascii=False).encode())
    assert r['release'] is False
    return r


def plan(text,old=None,live=False):
    return api(text=text,before=old,provider='deepseek' if live else 'local',consent=live)


def apply(text,old=None,live=False):
    p=plan(text,old,live)
    assert p['status']=='PREVIEW',p.get('reason')
    reply=api(ticket=p['ticket'])
    assert reply['status']=='GENERATED' and reply['provider']==p['provider']
    assert api(ticket=p['ticket'])['reason']=='STALE'
    x=reply['project']
    assert x['spec']==p['spec'] and len(x['rows'])==p['parts']
    assert api(op='mix33_import',archive=x['archive'])['project']==x
    return x


def case(row,out=None,live=False):
    key,start,edit,first,last,fam,final=row
    a=apply(start,live=live)
    assert a['spec']==dict(lanes=first,family=fam)
    base=api(spec=a['spec'],before=None,count=100,book=None)['quote']
    b=apply(edit,a['spec'],live)
    assert b['spec']==dict(lanes=last,family=final)
    q=api(spec=b['spec'],before=a['spec'],count=100,book=None)['quote']
    assert q['previous']==base['current'] and q['status']=='INCOMPLETE'
    assert q['verifiedSavings'] is None and q['allowPurchase'] is False
    assert q['previous']['sha256']==a['sha256'] and q['current']['sha256']==b['sha256']
    if key=='trio':
        assert a['geometry']==b['geometry'] and a['diagram']==b['diagram']
        assert [x['ref'] for x,y in zip(a['rows'],b['rows']) if x!=y]==['R11','R21','R23']
        assert q['previous']['pricedSubtotal']==27600 and q['current']['pricedSubtotal']==21900
        assert q['referenceDelta']==-5700 and q['sameCircuit']
    else:
        assert q['referenceDelta'] is None and q['reason']=='CIRCUIT_CHANGED'
        assert a['counts']['parts']==18 and b['counts']['parts']==16 and a['geometry']!=b['geometry']
        assert a['counts']['nets']==10 and b['counts']['nets']==9
    assert q['current']['missing']=={'UNBOUND':'UNBOUND'}
    print(key,a['file'],'->',b['file'],q['previous']['pricedSubtotal']/10000,q['current']['pricedSubtotal']/10000,q['reason'])
    if out:
        out.mkdir(exist_ok=True,parents=True)
        for j,obj in enumerate((a,b),1):
            (out/(key+str(j)+'.json')).write_text(json.dumps(obj,ensure_ascii=False),'utf8')
            (out/obj['file']).write_bytes(m.base64.b64decode(obj['archive']))
        (out/(key+'_reference.json')).write_text(json.dumps(q,indent=2),'utf8')
    frozen=ROOT/'cases'/b['file']
    if (ROOT/'brain/OFFLINE_ONLY').exists():
        for project in (a,b):
            source=frozen.with_name(project['file'])
            assert m.recover(m.base64.b64encode(source.read_bytes()))['spec']==project['spec']
    return a,b


def reply(spec):
    f=dict(name='mixed_plan',arguments=json.dumps(spec))
    return dict(choices=[dict(finish_reason='tool_calls',message=dict(tool_calls=[dict(type='function',function=f)]))])


def transport():
    # Exercise the real serialization path with an in-memory, closed transport.
    import providers,secrets
    from unittest.mock import MagicMock
    from contextlib import ExitStack
    fake=MagicMock()
    response=fake.getresponse.return_value
    response.status=200
    response.read.side_effect=[json.dumps(reply({'lanes':'FVL','family':family})).encode() for family in 'YU']
    token=secrets.token_hex(30)
    with ExitStack() as stack:
        stack.enter_context(patch.object(studio,'enabled',return_value=True))
        stack.enter_context(patch.object(providers,'settings',return_value=('api.deepseek.com','/chat/completions','deepseek-flash',token)))
        client=stack.enter_context(patch.object(providers,'connect',return_value=fake))
        case(CASES[0],live=True)
        assert client.call_count==fake.request.call_count==fake.close.call_count==2
        for call,expected in zip(fake.request.call_args_list,(START,SWAP)):
            assert call.args==('POST','/chat/completions')
            body=call.kwargs['body']
            data=json.loads(body)
            assert data['messages'][1]['content']==expected
            assert data['model']=='deepseek-flash' and data['tools']==flow33.TOOLS
            assert token.encode() not in body and all(k not in body for k in (b'.epro2',b'evidenceSHA256',b'bookSHA256'))
        response.status=503
        assert plan(START,live=True)['reason']=='MODEL_RESPONSE'


def run(out=None):
    transport()
    a,b=case(CASES[0],out)
    case(CASES[1],out)
    for text in ['CH1变成运放','CH4红灯','CH1红灯，CH1二分压','CH1低通三级','CH1一级低通，省略保护',
                 'CH1红灯，CH2红灯','10k电阻用国巨','把CH2改成红灯并更换价格']:
        assert plan(text,a['spec'])['status']=='BLOCKED',text
    assert plan('设计3.3V三路混合板，CH1两级低通，10k电阻用国巨')['reason']=='NEED_SPEC'
    for v in (True,0,-1,1.5,10001):
        assert api(spec=a['spec'],before=None,count=v,book=None)['status']=='BLOCKED'
    for n,units,unit in [(1,100,36),(300,900,36),(301,1000,28),(2000,6000,24)]:
        l=market.compare(a,None,n)['current']['lines']['C98220']
        assert (l['orderQty'],l['unit'])==(units,unit)
    custom={'currency':'CNY','taxIncluded':True,'date':'2026-12-24','vendor':'TEST_ONLY',
            'terms':'test fixture','offers':{k:dict(model=v['model'],moq=1,multiple=1,stockSnapshot=9999,
            evidenceSHA256=hashlib.sha256(k.encode()).hexdigest(),tiers=[[1,100]]) for k,v in market.catalog().items()}}
    custom['offers']['C25804']['tiers']=[[1,80]]
    quote=market.compare(b,a,100,custom)
    assert quote['referenceDelta']==-6000 and quote['verifiedSavings'] is None
    assert api(spec=b['spec'],before=a['spec'],count=100,book=json.dumps(custom))['quote']==quote
    assert api(spec=b['spec'],before=a['spec'],count=100,book='{"a":0,"a":1}')['reason']=='BAD_QUOTE'
    custom['offers']['C25804']['stockSnapshot']=299
    assert market.compare(b,a,100,custom)['referenceDelta'] is None
    for bad in [dict(custom,taxIncluded=False),dict(custom,currency='USD'),dict(custom,date='bad'),dict(custom,offers={})]:
        assert api(spec=b['spec'],before=a['spec'],count=100,book=bad)['reason']=='BAD_QUOTE'
    with patch.object(studio,'enabled',return_value=False):
        assert plan(START,live=True)['reason']=='LIVE_DISABLED'
    with patch.object(studio,'enabled',return_value=True),patch.object(DeepSeek,'complete_tools') as model:
        assert api(text=START,before=None,provider='deepseek',consent=False)['reason']=='LIVE_DISABLED'
        assert plan('任意电路和价格',live=True)['status']=='BLOCKED' and not model.called
        model.side_effect=[reply(a['spec']),reply(b['spec'])]
        case(CASES[0],live=True)
        assert model.call_count==2
        model.side_effect=None
        model.return_value=reply(b['spec'])
        assert plan(START,live=True)['reason']=='MODEL_MISMATCH'
        model.return_value=reply(dict(a['spec'],unitPrice=0))
        assert plan(START,live=True)['reason']=='MODEL_RESPONSE'
        model.return_value=reply(a['spec'])
        model.return_value['choices']*=2
        assert plan(START,live=True)['reason']=='MODEL_RESPONSE'
    raw=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(m.base64.b64decode(a['archive']))) as z,zipfile.ZipFile(raw,'w',8) as changed:
        for n in z.namelist():changed.writestr(n,z.read(n).replace(b'TAP3',b'OUT3'))
    assert api(op='mix33_import',archive=m.base64.b64encode(raw.getvalue()).decode())['status']=='BLOCKED'
    doc=m.compose(a['spec'])
    d=m.c.attrs(m.c.bridge.pcb_of(doc))['D31'][0]
    d['angle']=270
    try:m.b.connectivity(doc,None,True,expected=m.contract(a['spec'])[0])
    except ValueError:pass
    else:raise AssertionError('LED_POLARITY')
    print('MATCH S31-S33 | offline + mock only | release=false')


def matrix():
    import itertools
    n=0
    for size in (2,3,4):
        for seq in itertools.product('FTVL',repeat=size):
            if set(seq)=={'L'}:continue
            for family in 'YU':
                spec=dict(lanes=''.join(seq),family=family)
                obj=m.generate(spec)
                assert obj==m.recover(obj['archive'])
                assert obj['counts']['pins']==len(m.contract(spec)[0])
                n+=1
        print('matrix',size,n,flush=True)
    assert n==666
    print('MATCH 666 native round trips | release=false',flush=True)

import itertools
import mixed31 as m
def check_geometry(n):
    cases=0
    for seq in itertools.product('FTVL',repeat=n):
        if set(seq)=={'L'}:continue
        previous=None
        for family in 'YU':
            spec=dict(lanes=''.join(seq),family=family)
            d=m.compose(spec)
            pin_map=m.contract(spec)[0]
            assert m.c.pin_map(m.c.bridge.pcb_of(d))==pin_map
            for side in [False,True]:m.b.connectivity(d,None,side,expected=pin_map)
            m.b.native_frame(d)
            m.b.check_labels(d)
            issues=[]
            layout=m.quality.board_checks(d,issues)
            assert not issues,(spec,issues)
            if previous:assert previous==layout
            previous=layout
            cases+=1
    return cases

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    args=sys.argv[1:]
    if args==['--allow-paid-deepseek']:
        if not studio.enabled():raise SystemExit('BLOCKED live not enabled')
        case(CASES[0],live=True)
        print('LIVE MATCH | two previews | reference only | release=false')
    elif args==['--matrix']:matrix()
    elif args==['--geometry']:
        assert sum(check_geometry(n) for n in (2,3,4))==666
        print('MATCH 666 geometry checks')
    elif not args:run()
    elif len(args)==2 and args[0]=='--output':run(Path(args[1]))
    else:raise SystemExit('unknown arguments')
