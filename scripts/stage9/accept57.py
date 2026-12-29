"""S55-S57 offline tests through the production JSON boundary."""
from pathlib import Path
import sys
import json
import hashlib
import base64
from copy import deepcopy

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(Path(__file__).resolve().parent)]
from accept54 import b64, blocked, rpc, studio, n

SOURCE='S54_E_after.epro2'
PIN='ff4544d57bd398931e6f55b41b1a3fc5dad1f9ef9977b2ee5728319d0fe7f0dd'
NAME='CP42_FFLT_H_G.epro2'
RECEIPT='S57_'+NAME+'_edit.json'
REQUEST=dict(text='新增第四路两级低通',boards=100,capUSD=180000,minRating=50)


def call(source,action='preview',**kw):
    body=dict(op='native57',source=source,action=action,**kw)
    data=json.dumps(body,ensure_ascii=False).encode()
    assert len(data)<=1080000
    ret=json.loads(json.dumps(studio.handle_reopen(data)))
    assert ret['release'] is False
    return ret


def tests(folder,out=None):
    raw=(folder/SOURCE).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==PIN
    source=b64(raw)
    opened=rpc(source,'inspect')
    assert opened['info']['lanes']=='FFL' and opened['info']['discardedFills']==2
    def preview(**changes):
        return call(source,**dict(REQUEST,**changes))
    keep=preview(text='保持功能比价',minRating=75)
    assert keep['report']['decision']=='KEEP' and not keep['report']['pins']
    blocked(call(source,'confirm',ticket=keep['ticket'],**dict(REQUEST,text='保持功能比价',minRating=75)),'KEEP57')
    same=preview(text='保持功能比价')
    r=same['report']
    assert (r['baselinePrice'],r['targetPrice'],r['sameFunctionDelta'])==(129900,127100,-2800)
    assert r['swappedRefs']==['R11','R21'] and not r['pins'] and not r['expansionDelta']
    assert r['samePinMap'] and r['sameGeometry'] and r['baselineEligible']
    blocked(preview(minRating=49),'RATING57')
    blocked(preview(minRating=True),'RATING57')
    blocked(preview(text='新增第四路两级低通并删掉CH1'),'EDIT57')
    blocked(preview(boards=True),'COUNT54')
    print('S55 MATCH | native E, 75V keep, 50V scenario, identical nets and geometry, invalid requests blocked',flush=True)
    locked=preview(minRating=75)
    assert locked['report']['decision']=='OVER_BUDGET' and locked['report']['headroom']==-4100
    assert any(x['reason']=='RATING' for x in locked['report']['choices'])
    blocked(call(source,'confirm',ticket=locked['ticket'],**dict(REQUEST,minRating=75)),'BUDGET54')
    for cmd,lane in [('一级低通','F'),('红灯','L'),('二分压','V')]:
        view=preview(text='新增第四路'+cmd)['report']
        assert view['targetSpec']['lanes']=='FFL'+lane and len(view['pins'])==8
    stock=preview(boards=526,capUSD=9990000)['report']
    assert any(c['reason']=='PRICE_OR_STOCK' and c['supplier']=='C115324' for c in stock['choices'])
    assert stock['targetRating']==75 and stock['sameFunctionDelta']==0
    plan=preview()
    r=plan['report']
    assert r['decision']=='READY' and 'project' not in plan
    assert (r['sourcePrice'],r['baselinePrice'],r['targetPrice'])==(129900,184100,178500)
    assert (r['expansionDelta'],r['sameFunctionDelta'],r['headroom'])==(54200,-5600,1500)
    assert r['swappedRefs']==['R11','R21','R41','R42'] and r['targetFile']==NAME
    assert r['mainland']==18 and r['verifiedSavings'] is None and not r['allowPurchase']
    assert r['boardQuote']=='INCOMPLETE' and r['nativeStatus']=='NOT_RUN'
    assert len(r['pins'])==12 and all(a is None for a,b in r['pins'].values())
    assert r['pins']['J8.1']==[None,'OUT4'] and r['pins']['R42.1']==[None,'MID4']
    blocked(call(source,'confirm',ticket=plan['ticket'],**dict(REQUEST,capUSD=190000)),'STALE54')
    assert preview(capUSD=178499)['report']['decision']=='OVER_BUDGET'
    assert preview(capUSD=178500)['report']['decision']=='READY'
    print('S56 MATCH | four CH4 modes, 12 added pins, separate costs, stock fallback, cap boundary, stale blocked',flush=True)
    issued=call(source,'confirm',ticket=plan['ticket'],**REQUEST)
    assert issued['status']=='GENERATED',issued.get('reason')
    dest=issued['project']
    receipt=issued['receipt']
    assert dest['native']['status']=='PENDING' and receipt['report']==r
    assert dest['counts']['nets']==10 and dest['counts']['pins']==36
    assert dest['origin']['allMainland'] and dest['counts']['parts']==18
    blocked(call(dest['archive'],**REQUEST),'RANGE57')
    labels=dest['diagram']['labels']
    for i in range(1,5):
        anchor,=[y for k,x,y,t,*_ in labels if k=='Designator' and t==f'J{2*i-1}']
        refs=[t for k,x,y,t,*_ in labels if k=='Designator' and anchor-17<=y<anchor+119]
        assert len(refs)==(6 if i==4 else 4)
        assert set(refs)=={r['ref'] for r in dest['rows'] if r['ref'] in (f'J{2*i-1}',f'J{2*i}') or r['ref'][1]==str(i) and r['ref'][0]!='J'}
    def replay(obj,archive=dest['archive'],src=source):
        return call(src,'replay',raw=json.dumps(obj),archive=archive)
    matched=replay(receipt)
    assert matched['status']=='MATCH' and matched['report']==r
    altered=deepcopy(receipt)
    altered['report']['sameFunctionDelta']=-10000
    altered['ticket']=n.digest(altered['report'])
    blocked(replay(altered),'REPLAY54')
    blocked(replay(receipt,issued['previous']['archive']),'REPLAY54')
    blocked(replay(receipt,src=issued['previous']['archive']),'REPLAY54')
    assert (folder/SOURCE).read_bytes()==raw
    print('S57 MATCH | FFLT 18 parts 36 pins 10 nets, channel rows, receipt replay, wrong file or amount rejected',flush=True)
    if out:
        out.mkdir(parents=True,exist_ok=True)
        (out/NAME).write_bytes(base64.b64decode(dest['archive']))
        fixtures=dict(source=source,opened=opened,keep=keep,same=same,locked=locked,preview=plan,issued=issued,matched=matched)
        for filename,obj in [(RECEIPT,receipt),('altered57.json',altered),('fixture57.json',fixtures)]:
            (out/filename).write_bytes(json.dumps(obj,ensure_ascii=False,indent=2).encode())


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'cases',Path(sys.argv[2]) if len(sys.argv)>2 else None)
