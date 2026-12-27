"""S46–S48 local tests. Only bundled synthetic prices and prior reviewed files."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import board48 as b
import studio
from providers import strict

FILE = 'CP42_TVL_H_G.epro2'
BUDGET = 'S45_'+FILE+'_budget.json'


def load(folder):
    return base64.b64encode((folder/FILE).read_bytes()).decode(), strict((folder/BUDGET).read_bytes())


def rpc(archive, action, proof=None, raw=None):
    body=dict(op='board48',action=action,archive=archive)
    if proof is not None:
        body['proof45']=proof
    if raw is not None:
        body['raw']=raw if type(raw) is str else json.dumps(raw)
    request=json.dumps(body).encode()
    assert len(request)<=1080000
    answer=studio.handle_reopen(request)
    assert answer['release'] is False
    return json.loads(json.dumps(answer))


def tests(folder, out=None):
    archive, proof=load(folder)
    bound=b.mixed.recover(archive)
    assert bound['sha256']==proof['report']['finalSHA256']
    record,versions=b.source(bound,proof)
    template=rpc(archive,'template',proof)
    assert template['template']['batches']['C']['amounts']['other'] is None
    demo=rpc(archive,'demo',proof)
    packet=demo['packet']
    q=packet['quote']
    def evaluate(obj):
        return b.evaluate(obj,record,versions,proof['ticket'])
    def change(keys,val):
        obj=deepcopy(q)
        sub=obj
        for k in keys[:-1]:sub=sub[k]
        sub[keys[-1]]=val
        return obj
    def reject(obj,code):
        try:evaluate(obj)
        except ValueError as e:
            assert str(e)==code, e
        else:raise AssertionError(code)
    for field,val in [('date','2026-01-02'),('currency','USD'),('taxIncluded',False),
                      ('terms','mismatch'),('vendor','different')]:
        reject(change(('batches','C',field),val),'MIXED_TERMS')
    for field,val in [('boards',101),('file','old.epro2')]:
        reject(change(('batches','A',field),val),'BINDING')
    for key in ('receiptTicket','finalSHA256'):
        reject(change((key,),'0'*64),'BINDING')
    reject(change(('batches','A','evidenceSHA256'),'bad'),'EVIDENCE')
    reject(change(('materials','offers','C115324','model'),'wrong'),'MATERIALS')
    reject(change(('mode',),'USER'),'MODE')
    user=deepcopy(q)
    user['mode']='USER'
    for group in [user['materials'],*user['batches'].values()]:
        group.update(vendor='SYNTHETIC-FIXTURE',terms='test only')
    assert evaluate(user)['source']=='USER_UNVERIFIED'
    print('S46 MATCH | template, three BOMs, date, tax, terms, vendor, SKU, evidence and project guards',flush=True)
    r=packet['report']
    assert r['source']=='DEMO' and r['verifiedSavings'] is None and not r['allowPurchase'] and not r['release']
    assert [r['stages'][k]['total'] for k in b.STAGES]==[1570000,1700000,1730000]
    assert (r['delta']['partsOnly'],r['delta']['sourcing'],r['delta']['net'])==(-50000,30000,160000)
    for fee in (False,-1,0.5,10**12+1,''):
        reject(change(('batches','C','amounts','assembly'),fee),'AMOUNT')
    fees=('batches','C','amounts','assembly')
    cheap=change(fees,300000)
    assert evaluate(cheap)['delta']['sourcing']==-50000
    assert evaluate(change(fees,350000))['delta']['sourcing']==0
    assert evaluate(change(fees,0))['stages']['C']['total']==1350000
    missing=change(fees,None)
    missing_sku=deepcopy(q)
    del missing_sku['materials']['offers']['C115324']
    short=change(('materials','offers','C5160785','stockSnapshot'),599)
    for gap in [missing,missing_sku,short]:
        result=evaluate(gap)
        assert result['scenario']=='INCOMPLETE' and result['delta'] is None
        assert result['stages']['C']['total'] is None
    assert evaluate(short)['stages']['C']['missing']['C5160785']=='STOCK_SHORT'
    minimum=change(('materials','offers','C115324','multiple'),300)
    assert evaluate(minimum)['stages']['C']['lines']['C115324']['orderQty']==600
    same=dict(versions, C=versions['B'])
    identical=b.make_input(record,same,proof['ticket'],True)
    assert b.evaluate(identical,record,same,proof['ticket'])['delta']['sourcing']==0
    identical['batches']['C']['amounts']['assembly']+=100
    try:b.evaluate(identical,record,same,proof['ticket'])
    except ValueError as err: assert str(err)=='MIXED_TERMS'
    else:raise AssertionError('same file with different fees')
    print('S47 MATCH | DEMO CNY 157 -> 170 -> 173, parts -5, board +3, break-even, missing fees, stock, rounding',flush=True)
    replay=rpc(archive,'replay',raw=packet)
    assert replay['status']=='MATCH' and replay['packet']==packet
    altered=deepcopy(packet)
    altered['report']['stages']['C']['total']=0
    altered['ticket']=b.digest(altered['report'])
    assert rpc(archive,'replay',raw=altered)['reason']=='REPLAY_MISMATCH'
    assert rpc(archive,'calculate',proof,'{"mode":"USER","mode":"DEMO"}')['reason']=='QUOTE_FORMAT'
    changed=rpc(archive,'calculate',proof,cheap)
    assert changed['packet']['report']==evaluate(cheap)
    gap=rpc(archive,'calculate',proof,missing)
    assert gap['packet']['report']['delta'] is None
    print('S48 MATCH | export, replay, altered total with refreshed digest, duplicate keys, no release',flush=True)
    if out:
        out.mkdir(parents=True,exist_ok=True)
        def dump(n,x):
            (out/n).write_text(json.dumps(x,ensure_ascii=False,indent=2),'utf8')
        dump('demo.json',q)
        dump('fee_missing.json',missing)
        dump('wrong_day.json',change(('batches','C','date'),'2026-01-02'))
        dump('short.json',short)
        dump('altered_record.json',altered)
        dump('fixture48.json',dict(project=bound,proof=proof,demo=demo,template=template,
                                  replay=replay,changed=changed,gap=gap))
        dump('S48_'+FILE+'_record.json',packet)


if __name__=='__main__':
    if not __debug__:raise SystemExit('No -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'cases',Path(sys.argv[2]) if len(sys.argv)>2 else None)
