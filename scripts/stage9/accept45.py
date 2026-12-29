"""S43–45 integration tests using the same offline handlers as the workbench."""
import base64
import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]/'brain')]
import accept42
import budget45
from accept42 import accept33, accept36, m, studio

EDIT = '把CH1改成两级低通，限大陆品牌，100套元件预算不超过14美元'
LOW = EDIT.replace('14美元','13美元')


def ask(project, text=None, **params):
    body = dict(op='budget45', archive=project['archive'], **params)
    if text is not None:
        body['text'] = text
    payload = json.dumps(body).encode()
    assert len(payload) <= 1080000
    out = studio.handle_reopen(payload)
    assert out['release'] is False
    return json.loads(json.dumps(out, allow_nan=False))


def run(folder=None):
    old = accept33.apply(accept33.START)
    assert ask(old, EDIT)['reason'] == 'BUDGET_HEADER'
    project = accept42.header(old, confirm=accept42.header(old)['ticket'])['project']
    assert project['file'] == 'CP42_FVL_Y_N.epro2'
    for text in (EDIT+'，去掉保护', EDIT.replace('CH1','CH4'), EDIT.replace('美元','元'),
                 EDIT.replace('100套','0套'), EDIT.replace('100套','10001套'),
                 EDIT.replace('14美元','0美元'), EDIT.replace('14美元','13.00001美元'),
                 EDIT.replace('限大陆品牌，',''), 'CH1改成红灯，'+EDIT,
                 '10k电阻改用国巨，'+EDIT):
        assert ask(project,text)['status']=='BLOCKED', text
    assert ask(project, EDIT, count=12)['reason']=='FIELDS'
    assert ask(project, EDIT.replace('100套','2331套'))['reason']=='BUDGET_GAP'
    low=ask(project, LOW)
    assert low['report']['decision']=='OVER_BUDGET' and low['report']['headroom']==-1500
    assert 'project' not in low and ask(project, LOW, confirm=low['ticket'])['reason']=='BUDGET_BLOCKED'
    boundary=ask(project,EDIT.replace('14美元','13.1500美元'))
    assert boundary['report']['decision']=='READY' and boundary['report']['headroom']==0
    assert ask(project,EDIT.replace('14美元','13.1499美元'))['report']['decision']=='OVER_BUDGET'
    assert ask(project,EDIT,confirm=boundary['ticket'])['reason']=='STALE'
    print('S43 MATCH | CP42 only, 10 malformed/conflicting constraints, stock, exact and over budget, stale',flush=True)
    out=ask(project,EDIT)
    r=out['report']
    assert (r['before'],r['edited'],r['final'])==(126600,137200,131500)
    assert (r['circuitDelta'],r['sourcingDelta'],r['headroom'])==(10600,-5700,8500)
    assert r['before']+r['circuitDelta']+r['sourcingDelta']==r['final']
    assert r['pinChanges']['R11.2']==['OUT1','MID1'] and len(r['pinChanges'])==6
    assert r['prices'][2]['C5160785']['subtotal']==99000
    assert r['mainland']==14 and r['nativeStatus']=='PENDING' and not r['allowPurchase']
    assert r['verifiedSavings'] is None and r['boardQuote']=='INCOMPLETE'
    applied=ask(project,EDIT,confirm=out['ticket'])
    target=applied['project']
    assert target['file']=='CP42_TVL_H_G.epro2' and target['sha256']==r['finalSHA256']
    assert target['spec']['header']==project['spec']['header'] and target['geometry']!=project['geometry']
    assert target['diagram']!=project['diagram'] and target['counts']['pins']==28 and target['counts']['nets']==8
    assert target['origin']['allMainland']
    quote=accept36.rpc(target,project)['quote']
    assert quote['current']['scenarioBOM']==131500 and quote['reason']=='CIRCUIT_CHANGED'
    assert quote['referenceDelta'] is None
    keep=ask(target,EDIT.replace('把CH1改成两级低通','保持电路'))
    assert keep['report']['decision']=='KEEP'
    assert ask(target,keep['report']['text'],confirm=keep['ticket'])['reason']=='BUDGET_BLOCKED'
    assert ask(project,EDIT.replace('把CH1改成两级低通','保持电路'))['report']['sourcingDelta']==-4300
    for lanes, new in [('FV','TV'),('FVL','TVL'),('FVLF','TVLF')]:
        src=m.generate(dict(project['spec'],lanes=lanes))
        plan=ask(src,EDIT.replace('14美元','30美元'))['report']
        assert plan['finalSpec']['lanes']==new and plan['decision']=='READY'
    print('S44 MATCH | 2/3/4 lanes, +1.0600 functionality, -0.5700 sourcing, 14/14, 28 pins, 8 nets',flush=True)
    receipt=applied['receipt']
    reopened=accept33.api(op='mix33_import',archive=target['archive'])['project']
    verified=ask(reopened,receipt=receipt)
    assert verified['status']=='MATCH' and verified['originalBytesVerified'] is False
    assert ask(project,receipt=receipt)['reason']=='RECEIPT_MISMATCH'
    for field,value in [('final',0),('release',True),('currency','CNY'),('headroom',0),
                        ('boardQuote','COMPLETE'),('verifiedSavings',0.57),('bookSHA256','0'*64)]:
        bad=deepcopy(receipt)
        bad['report'][field]=value
        bad['ticket']=budget45.digest(bad['report'])
        assert ask(reopened,receipt=bad)['reason']=='RECEIPT_MISMATCH'
    assert ask(dict(target,archive='bad'),receipt=receipt)['reason']=='UNSUPPORTED_IMPORT'
    prices=budget45.optimize39.supply38.catalog37.prices
    def changed(*args):
        items=deepcopy(prices(*args))
        if 'C5160785' in items:
            items['C5160785']['stockSnapshot']-=1
        return items
    with patch.object(budget45.optimize39.supply38.catalog37,'prices',changed):
        assert ask(project,EDIT,confirm=out['ticket'])['reason']=='STALE'
        assert ask(reopened,receipt=receipt)['reason']=='RECEIPT_MISMATCH'
    print('S45 MATCH | reprice, reopen, wrong file, 7 altered receipts and price drift blocked | release=false',flush=True)
    if folder:
        folder.mkdir(parents=True,exist_ok=True)
        for x in [project,target]:
            (folder/x['file']).write_bytes(base64.b64decode(x['archive']))
        (folder/('S45_'+target['file']+'_budget.json')).write_text(json.dumps(receipt,ensure_ascii=False,indent=2),'utf8')
        (folder/'fixture.json').write_text(json.dumps(dict(project=project,low=low,out=out,applied=applied,verified=verified)),'utf8')


if __name__=='__main__':
    if not __debug__:raise SystemExit('No -O')
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
