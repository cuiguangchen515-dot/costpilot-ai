"""Verify S78 exports from the running workbench, without network or a model key."""
from pathlib import Path
import base64
import hashlib
import json
import io
import zipfile
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
from providers import strict
import accept72
import accept75
import check69
import core_tools as core
import mcu63
import studio
from supply38 import digest

# Exact uncompressed inputs from Muse_return_S63.zip, SHA-256 47d2720c2ff62ccbb9ead51fbe4525112ddd2aa1a689632aa7700b9e82431fa8.
# Only the LED project has prior native DRC evidence.
S63 = {
    'ADC': {'project2.json':'82d44295e6dec340302caddc068a2022cdd22ebebda406f3cc642ff9cc1974e9',
            'CP63_MCU_ADC.epru':'87a79dd1aa937eac387d6f85972843f3b3c0c03aff2c017488145fd530634021'},
    'LED': {'project2.json':'12a9a404caa0304ac73e0e5aa4f4f60489ed9a71294e7747c8d79bad020b2bef',
            'CP63_MCU_LED.epru':'7642ee1be3fdb8db6b4069c3a8c30ab66f40fc7d1529dc0d413552b3bcaff28b'}
}
ORIGINAL = 'C23162_C2846678'
CHOICE = 'C23162_C6119883'
EXPECTED = {
    ('ADC',100): [347800,339500,349000,340700,351800,343500],
    ('LED',100): [336600,328300,337800,329500,340600,332300],
    ('LED',200): [599600,583000,602000,585400,607600,591000],
}


def request(**body):
    raw = json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
    response = studio.handle_reopen(raw)
    assert response['release'] is False
    return response


def match(project, saved, boards=100, family='CP63'):
    return request(op='compare78',family=family,boards=boards,archive=project['archive'],saved=saved)


def audit(report, project, count):
    assert report['sha256']==project['sha256'] and report['boards']==count
    assert report['book']['mode']=='REFERENCE' and report['book']['currency']=='USD'
    assert report['bookSHA256']==digest(report['book'])
    assert report['release'] is report['allowPurchase'] is report['evidenceVerified'] is False
    assert report['boardQuote']=='INCOMPLETE' and report['verifiedSavings'] is None
    options = report['options']
    assert [o['amount'] for o in options]==EXPECTED[project['variant'],count]
    assert options[0]['id']==ORIGINAL and report['lowest']==CHOICE
    assert report['mainlandLowest']=='C2907034_C6119883'
    assert [r['supplier'] for r in project['rows']]==[v['supplier'] for v in options[0]['rows']]
    for option in options:
        total = 0
        for code, line in option['lines'].items():
            offer = report['book']['offers'][code]
            refs = sorted(r['ref'] for r in option['rows'] if r['supplier']==code)
            assert refs==line['refs']
            need = len(refs)*count
            order = max(need,offer['moq'])
            order += -order % offer['multiple']
            threshold, unit = max((n,u) for n,u in offer['tiers'] if n<=order)
            assert order<=offer['stockSnapshot']
            assert (need,order,threshold,unit,order*unit)==tuple(
                line[k] for k in ('need','orderQty','threshold','unit','subtotal'))
            total += order*unit
        assert total==option['amount'] and option['delta']==total-options[0]['amount']
    selected = next(o for o in options if o['id']==CHOICE)
    assert selected['changes']=={'C2846678':'C6119883'}
    assert selected['review']=='PART_REVIEW_REQUIRED'


def verify(folder):
    if not __debug__:
        raise ValueError('Disable -O')
    def file(name):
        f = folder/name
        if not 0<f.stat().st_size<=375000:
            raise ValueError('Invalid size '+name)
        return f
    data = {}
    for name,variant,count,choice in [('adc','ADC',100,ORIGINAL),('led','LED',100,CHOICE),
                                      ('reopened','LED',100,CHOICE),('led200','LED',200,ORIGINAL)]:
        path = file(name+'.epro2')
        raw = path.read_bytes()
        archive = base64.b64encode(raw).decode()
        opened = request(op='mcu63',action='open',archive=archive,boards=count)
        assert opened['status']=='IMPORTED', (name,opened.get('reason'))
        p = opened['project']
        assert p['variant']==variant and p['quote']['boards']==count
        assert p['sha256']==hashlib.sha256(raw).hexdigest() and p['archive']==archive
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            assert len(z.namelist())==2
            assert {k:hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()}==S63[variant]
        accept75.verify(p,core.docs(path),mcu63.contract(variant))
        saved = file(name+'.json').read_text('utf-8-sig')
        result = match(p,saved,count)
        assert result['status']=='MATCHED' and result['selected']==choice,(name,result.get('reason'))
        audit(result['report'],p,count)
        data[name] = p
        print('MATCH',name,p['sha256'][:12],count,choice,'baseline USD x10000',
              result['report']['options'][0]['amount'],flush=True)
    old,new = data['adc'],data['led']
    assert old['sha256']!=new['sha256']==data['reopened']['sha256']==data['led200']['sha256']
    assert old['geometry']!=new['geometry'] and old['diagram']!=new['diagram']
    assert mcu63.delta(old,new)['pinChanges']==[dict(lead=3,previous='ADC_IN',target='LED_IO')]
    ctx = accept72.context(old,'CP63')
    expected = accept72.generated(ctx,accept72.plan(ctx,'PA2 改为状态灯'))['receipt']
    # ZIP compression may vary. The original two internal files were recovered above.
    expected['sha256'] = new['sha256']
    assert digest(expected)==digest(strict(file('led-design.json').read_text('utf-8-sig'))),'RECEIPT_DRIFT'
    check69.verify(file('led.epro2'),file('led.json'),file('led.csv'))
    assert digest(strict(file('led.json').read_text('utf-8-sig')))==digest(
        strict(file('reopened.json').read_text('utf-8-sig')))
    print('S63 input members MATCH | LED historical native evidence only | new DRC NOT_RUN')
    print('S78 EXPORTS MATCH | 4 projects | 4 reports | receipt | candidate BOM | release=false')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('check78.py exports')
    verify(Path(sys.argv[1]))
