"""Offline end-to-end and negative cases. Works from repo and standalone ZIP."""
import base64,io,itertools,json,math,sys,zipfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import studio,bank28 as b,flow30 as f

DUO='设计 2 路 RC 低通，每级 10kΩ，CH1 一级 10nF，CH2 一级 15nF'
QUAD='做 4 路 RC 低通，每级 10kΩ，CH1 一级 10nF，CH2 两级 15nF，CH3 一级 15nF，CH4 两级 10nF'
CASES=[('duo',DUO,'把 CH2 改成两级 10nF',[[1,10],[2,10]],12000),
       ('quad',QUAD,'把 CH3 电容改为 10nF',[[1,10],[2,15],[1,10],[2,10]],-18000)]


def api(**kw):
    op=kw.pop('op','bank30')
    fn=studio.handle_reopen if op=='bank30_import' else studio.handle
    r=fn(json.dumps(dict(op=op,**kw)).encode())
    assert r['release'] is False
    return r


def plan(text,before=None,live=False):
    return api(text=text,before=before,provider='deepseek' if live else 'local',consent=live)


def apply(text,before=None):
    p=plan(text,before)
    assert p['status']=='PREVIEW',p
    a=api(ticket=p['ticket'])
    assert a['status']=='GENERATED',a.get('reason')
    assert api(ticket=p['ticket'])['reason']=='STALE'
    obj=a['project']
    assert obj['spec']==p['spec'] and len(obj['rows'])==p['parts']
    assert api(op='bank30_import',archive=obj['archive'])['project']==obj
    return obj


def run(out=None):
    for key,start,edit,want,delta in CASES:
        x=apply(start)
        cost=api(spec=x['spec'],before=None,count=100)['current']
        y=apply(edit,x['spec'])
        assert y['spec']==want and x['sha256']!=y['sha256']
        q=api(spec=want,before=x['spec'],count=100)
        assert cost==q['previous'] and q['delta']==delta
        assert q['current']['verifiedSavingsCNY'] is None and not q['current']['allowPurchase']
        for i,(a,hz) in enumerate(zip(want,y['hz'])):
            s=2j*math.pi*hz*a[1]*1e-5
            assert abs(abs(1+s if a[0]==1 else 1+3*s+s*s)**2-2)<.00001
            if a==x['spec'][i]:
                refs=lambda obj:{r['ref']:r for r in obj['rows'] if r['ref'][1]==str(i+1) and r['ref'][0]!='J'}
                assert refs(x)==refs(y)
        print(key,x['counts']['parts'],'->',y['counts']['parts'],y['hz'],'DEMO',cost['total']/10000,'->',q['current']['total']/10000)
        if out:
            for j,o in enumerate([x,y],1):
                (out/(key+str(j)+'.json')).write_text(json.dumps(o),encoding='utf8')
            (out/y['file']).write_bytes(base64.b64decode(y['archive']))
            (out/(key+'_quote.json')).write_text(json.dumps(q,indent=2),encoding='utf8')
        frozen=ROOT/'cases'/y['file']
        if (ROOT/'brain/OFFLINE_ONLY').exists():
            assert b.recover(base64.b64encode(frozen.read_bytes()))['spec']==want
    for text in ('做 6 路 RC','CH1 三级 10nF','把 CH2 改为 100nF','CH1 一级，CH1 两级','CH3 两级','CH2 两级并加运放'):
        assert plan(text,[[1,15],[1,10]])['status']=='BLOCKED'
    for spec in ([[True,10],[2,15]],[],[[1,10]]*5):
        assert api(spec=spec,before=None,count=1)['status']=='BLOCKED'
    for count in (True,0,-1,10001,1.4):
        assert api(spec=want,before=None,count=count)['status']=='BLOCKED'
    with patch.object(studio,'enabled',return_value=False):
        assert plan(DUO,live=True)['reason']=='LIVE_DISABLED'
    def fake(lanes):
        fun=dict(name='bank_plan',arguments=json.dumps(dict(lanes=lanes)))
        return dict(choices=[dict(finish_reason='tool_calls',message=dict(tool_calls=[dict(type='function',function=fun)]))])
    with patch.object(studio,'enabled',return_value=True),patch.object(f.DeepSeek,'complete_tools') as model:
        model.return_value=fake([[1,10],[1,15]])
        assert plan(DUO,live=True)['status']=='PREVIEW'
        assert plan(QUAD,live=True)['reason']=='MODEL_MISMATCH'
        model.return_value=fake([[1,10],[2,10]])
        assert plan(CASES[0][2],[[1,10],[1,15]],True)['status']=='PREVIEW'
        model.return_value={}
        assert plan(DUO,live=True)['reason']=='MODEL_RESPONSE'
    raw=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(y['archive']))) as z,zipfile.ZipFile(raw,'w',8) as altered:
        for k in z.namelist():
            altered.writestr(k,z.read(k).replace(b'OUT1',b'OUT9'))
    assert api(op='bank30_import',archive=base64.b64encode(raw.getvalue()).decode())['status']=='BLOCKED'
    for board in (True,False):
        doc=b.compose(want,b.name(want))
        src=b.c.bridge.pcb_of(doc) if board else b.c.page(doc)
        src.remove(next(v for v in src if v[0]=='LINE'))
        try:b.connectivity(doc,want,board)
        except ValueError:pass
        else:raise AssertionError('OPEN')
    for issue in ['FRAME_OR_TITLE','OFF_GRID']:
        d=b.compose(want,b.name(want))
        page=b.c.page(d)
        if issue=='FRAME_OR_TITLE':b.items(page,'TEXT')[0][1].update(x=770,y=700)
        else:b.items(page,'COMPONENT')[1][1]['x']+=1
        try:b.native_frame(d)
        except ValueError as exc:assert str(exc)==issue
        else:raise AssertionError(issue)
    print('MATCH | local studio API, mocked DeepSeek, tampering, disconnect, bounds | release=false')


def matrix():
    n=0
    for length in (2,3,4):
        for case in itertools.product([[1,10],[1,15],[2,10],[2,15]],repeat=length):
            spec=list(case)
            obj=b.generate(spec)
            pc=b.c.bridge.pcb_of
            prev=pc(b.compose(spec,'SAME',legacy=True))
            assert prev==pc(b.compose(spec,'SAME'))
            assert obj==b.recover(obj['archive'])
            n+=1
    assert n==336
    print('MATCH',n,'round trips')


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    if '--matrix' in sys.argv:matrix()
    else:run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
