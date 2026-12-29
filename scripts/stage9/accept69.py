"""Exercise the actual offline dispatcher and cost model with fixed, synthetic offers."""
from pathlib import Path
import base64
import csv
import hashlib
import io
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
import studio
import procure69 as q
import layout66
import mcu63


def rpc(p, count=100, family='CP66', text=None, **fields):
    body = dict(op='parts69', family=family, archive=p['archive'], boards=count, csv=text, **fields)
    res = studio.handle_reopen(json.dumps(body).encode())
    assert res['release'] is False
    return res


def demo():
    buf = io.StringIO(newline='')
    out = csv.writer(buf)
    out.writerow(q.HEADER)
    for i, (k, model) in enumerate(sorted(q.MODELS.items())):
        for t, u in [(10, 400+i), (200, 300+i)]:
            out.writerow(['DEMO', '2026-12-01', 'TEST_ONLY', 'CNY', 'true', k, model, 50000,
                          10, 10, t, u, hashlib.sha256(('fictional:'+k).encode()).hexdigest()])
    return buf.getvalue()


def tests(dest=None):
    for family, mode, mod in [('CP63','LED',mcu63), ('CP63','ADC',mcu63),
                              ('CP66','2L',layout66), ('CP66','4L',layout66)]:
        p = mod.generate(mode, 100)
        ret = rpc(p, family=family)
        assert ret['status'] == 'QUOTED', ret.get('reason')
        d = ret['report']
        assert d['sha256'] == p['sha256'] and d['release'] is False
        assert d['verifiedSavings'] is None and d['boardQuote'] == 'INCOMPLETE'
        assert not d['evidenceVerified'] and not d['allowPurchase']
        assert all(v['factory'] is None for v in d['parts'].values())
        adc = mode == 'ADC'
        assert len(d['options']) == 6 and d['count'] == (10 if adc else 11)
        assert len(ret['template'].splitlines()) == (9 if adc else 11)
        for i, o in enumerate(d['options']):
            assert o['mainland'] == d['count'] - (2 if i < 2 else 0)
            assert len(o['lines']) == (5 if adc else 7)
            assert o['amount'] == [336600,328300,337800,329500,340600,332300][i]+(11200 if adc else 0)
            assert o['delta'] == o['amount']-d['options'][0]['amount']
            assert [v['ref'] for v in o['rows'] if v['supplier'] != v['original']] == [
                v['ref'] for v in p['rows'] if v['supplier'] in o['changes']]
        assert d['lowest'] == d['options'][1]['id'] and d['mainlandLowest'] == d['options'][3]['id']
        print(f'S67 MATCH | {family} {mode} | {d["count"]} refs | 6 scenarios', flush=True)
    old = rpc(p, 200)
    assert old['report']['options'][0]['amount'] == 599600
    one = q.report(p, 1, None)['options'][0]['lines']
    assert one['C23162']['orderQty'] == 100 and one['C23162']['need'] == 2
    assert one['C5160785']['extra'] == 16
    assert q.report(p, 10000, None)['lowest'] is None
    text = demo()
    submitted = rpc(p, text='\ufeff'+text)
    assert submitted['status'] == 'QUOTED', submitted.get('reason')
    record = submitted['report']
    assert record['book']['mode'] == 'DEMO' and not record['evidenceVerified']
    assert record['options'][0]['lines']['C23162']['unit'] == 303
    assert record['options'][0]['amount'] == sum((300+i)*n if n>=200 else (400+i)*n
              for i,k in enumerate(sorted(q.MODELS)) for n in [d['options'][0]['lines'].get(k,{}).get('need',0)])
    partial = '\n'.join(l for l in text.splitlines() if ',C23162,' not in l)
    missing = q.report(p, 100, partial)
    assert missing['options'][0]['amount'] is None and missing['options'][2]['amount'] is not None
    assert all(o['delta'] is None for o in missing['options'])
    short = q.report(p, 100, text.replace(',50000,', ',99,'))
    assert short['lowest'] is None and short['options'][0]['missing']['C23162'] == 'STOCK_SHORT'
    assert q.report(p, 100, text.replace('DEMO,','VENDOR,'))['book']['mode'] == 'SUBMITTED'
    cases = [('true,','false,','TAX'),('DEMO,','A,','MIXED_TERMS'),
             ('TEST_ONLY,','X,','MIXED_TERMS'),('2026-12-01','2026-11-30','MIXED_TERMS'),
             ('CNY,','USD,','MIXED_TERMS'),('50000,','100,','OFFER_CHANGED'),
             ('unit10000','unit','CSV_HEADER'),(',400,',',0,','TIERS'),
             (',10,10,10,',',0,10,10,','OFFER_CHANGED'),
             ('C115325,RS-03K1001FT','C115325,bad','OFFER_CHANGED'),
             (',200,300,',',10,300,','TIERS'),(',400,',',1.0,','INTEGER')]
    for a,b,reason in cases:
        try:q.quote_book(text.replace(a,b,1), set(q.MODELS))
        except ValueError as e:assert str(e)==reason,(str(e),reason)
        else:raise AssertionError(reason)
    for bad, reason in [(text.replace('CNY','USD'),'TERMS'), (text.replace('2026','2999'),'DATE'),
             (text.replace('RS-03K1001FT','other'),'PART_BINDING'),(text.replace(',10,10,',',10,0,'),'TIERS'),
             (text.replace(hashlib.sha256(b'fictional:C115325').hexdigest(),'xyz'),'EVIDENCE')]:
        try:q.quote_book(bad, set(q.MODELS))
        except ValueError as e:assert str(e)==reason,(str(e),reason)
        else:raise AssertionError(reason)
    for bad in [rpc(p,True),rpc(p,10001),rpc(p,0),rpc(p,rows=[]),rpc(p,family='CP63'),
                rpc(dict(archive='bad')),rpc(p,text=text.replace('true','false',1))]:
        assert bad['status']=='BLOCKED',bad.get('status')
    assert not q.compatible(d['parts']['C115325'],d['parts']['C23162'])
    assert not q.compatible(d['parts']['C93816'],d['parts']['C2846678'])
    assert not q.compatible(d['parts']['C23162'],dict(d['parts']['C23162'],package='0402'))
    print('S68/69 MATCH | 17 invalid quote cases, 7 RPC rejects, 3 spec mismatches | release=false')
    if dest:
        dest.mkdir(exist_ok=True, parents=True)
        for name, content in [('DEMO.csv',text),('BAD_TAX.csv',text.replace('true','false',1)),
                              ('PARTIAL.csv',partial),('template.csv',ret['template'])]:
            (dest/name).write_bytes(content.encode())
        (dest/'fixture69.json').write_bytes(json.dumps(dict(project=p, reference=ret, imported=submitted)).encode())
        (dest/p['file']).write_bytes(base64.b64decode(p['archive']))


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else None)
