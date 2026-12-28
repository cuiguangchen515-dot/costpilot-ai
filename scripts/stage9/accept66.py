"""Offline CP66 regression. No native DRC implied."""
from pathlib import Path
from copy import deepcopy
import sys,json,zipfile,io,base64
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(Path(__file__).resolve().parent)]
import layout66 as a
import studio
import accept63


def rpc(action,**kw):
    raw=json.dumps(dict(op='layout66',action=action,**kw)).encode()
    assert len(raw)<1080000
    res=studio.handle_reopen(raw)
    assert res['release'] is False
    return res


def mutations():
    src=a.compose('4L')
    cases=('disable','z','pour','via','trace','selector','gap','missing','pin','inner','span','omit')
    for case in cases:
        doc=deepcopy(src)
        pc=a.c.bridge.pcb_of(doc)
        def v(t):return a.items(pc,t)[0][1]
        if case=='disable':dict(a.items(pc,'LAYER'))['["LAYER",15]']['use']=False
        if case=='z':v('LAYER_PHYS')['zIndex']=0
        if case=='pour':a.items(pc,'POUR')[-1][1]['netName']='GND'
        if case=='via':v('VIA')['centerX']+=5
        if case=='trace':v('LINE')['endX']+=10
        if case=='selector':v('RULE_SELECTOR')['ruleKeyValue']={}
        if case=='gap':v('LINE')['width']=a.b.mil(15)
        if case=='missing':pc.remove(next(row for row in pc if row[0]=='POUR'))
        if case=='pin':v('PAD_NET')['padNet']='BAD'
        if case=='inner':next(x for _,x in a.items(pc,'LINE') if x['layerId']==16)['layerId']=15
        if case=='span':v('VIA')['unusedInnerLayers']=[15]
        if case=='omit':pc.remove(next(row for row in pc if row[0]=='LINE' and row[2]['layerId']==15))
        try:a.audit(doc,'4L')
        except ValueError:continue
        raise AssertionError(case)
    print('S65 MATCH | 12 invalid boards blocked',flush=True)


def tests(out=None):
    before=None
    seq={}
    for mode,cmd in [('2L','优化双层布局'),('4L','改为四层板'),('2L','改回双层板')]:
        params=dict(text=cmd,before=before,boards=100)
        view=rpc('preview',**params)
        assert view['status']=='PREVIEW',view.get('reason')
        assert 'project' not in view
        res=rpc('confirm',ticket=view['ticket'],**params)
        assert res['status']=='GENERATED' and view['info']==res['receipt']['info']
        proj=res['project']
        assert proj['variant']==mode and proj['nativeStatus']=='NOT_RUN' and proj['release'] is False
        assert proj['counts']==dict(parts=11,pins=28,nets=9,tracks=45,vias=8,pours=len(a.LAYERS[mode]),channels=11)
        assert proj['routes']['lengthMm']=={'2L':218.51,'4L':213.74}[mode]
        assert proj['routes']['baselineMm']==227.21 and proj['proof']['connected']==9
        assert proj['quote']['boardQuote']=='INCOMPLETE' and proj['quote']['verifiedSavings'] is None
        assert proj['quote']['pricedSubtotal']==85300 and len(proj['quote']['missing'])==5
        if mode in seq:
            assert seq[mode]['project']['sha256']==proj['sha256']
            break
        seq[mode]=res
        seq['preview'+mode]=view
        before=proj['archive']
        if out:
            out.mkdir(exist_ok=True,parents=True)
            f=out/proj['file']
            f.write_bytes(base64.b64decode(before))
            (out/(f.name+'.json')).write_bytes(json.dumps(res['receipt'],indent=2,ensure_ascii=False).encode())
        print('S64 MATCH',mode,proj['routes'],flush=True)
    assert seq['2L']['project']['rows']==seq['4L']['project']['rows']
    mutations()
    for qty in (100,200):
        item=rpc('open',archive=before,boards=qty)
        assert item['status']=='IMPORTED' and item['project']['archive']==before
        assert item['project']['quote']['pricedSubtotal']==(85300 if qty==100 else 147400)
        seq[str(qty)]=item
    accept63.blocked(rpc('preview',boards=100,text='生成六层板',before=None),'ROUTE_TEXT')
    accept63.blocked(rpc('preview',boards=100,text='改为四层板',before=before),'ROUTE_SAME')
    accept63.blocked(rpc('preview',boards=True,text='优化双层布局',before=None),'COUNT')
    accept63.blocked(rpc('confirm',boards=99,text='优化双层布局',before=None,ticket=seq['preview2L']['ticket']),'STALE')
    accept63.blocked(rpc('confirm',boards=100,text='改为四层板',before=None,ticket=seq['preview4L']['ticket']),'STALE')
    accept63.blocked(rpc('open',archive='bad',boards=100),'ROUTE_BLOCKED')
    data=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(before))) as z,zipfile.ZipFile(data,'w',8) as bad:
        for k in z.namelist():bad.writestr(k,z.read(k).replace(b'V33',b'V55'))
    accept63.blocked(rpc('open',archive=base64.b64encode(data.getvalue()).decode(),boards=100),'ROUTE_BLOCKED')
    if out:(out/'fixture66.json').write_bytes(json.dumps(seq).encode())
    print('S66 MATCH | 2L to 4L to 2L, stale, limits, reprice, reopen and drift | native pending | release=false')


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else None)
