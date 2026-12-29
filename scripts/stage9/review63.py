"""Verify this particular Muse return. Replays document data, not visual observations."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile
from datetime import datetime, timezone, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check63
import pymupdf

PIN = '47d2720c2ff62ccbb9ead51fbe4525112ddd2aa1a689632aa7700b9e82431fa8'
TZ = timezone(timedelta(hours=8))
NETS = ('LED_IO','LED_A','SWIO','SCL','SDA')


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def review(path, geometry=None):
    if not __debug__ or path.stat().st_size != 7412607 or digest(path) != PIN:
        raise ValueError('Expected the original Muse_return_S63.zip and Python without -O')
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        z.extractall(tmp)  # exact pinned input only
        root = Path(tmp)/'costpilot-s63-return'
        with contextlib.redirect_stdout(io.StringIO()):
            assert check63.audit(root)
        test = (root/'test.log').read_text('utf8')
        assert all(t in test for t in ('MATCH 83 files','S61 MATCH','S62 MATCH','S63 MATCH'))
        s = (root/'workbench.log').read_text('utf8')
        steps = dict(re.findall(r'=== (.*?) ===(.*?)(?=SHOT|$)',s,re.S))
        for name in ('adc confirmed','pc4 conflict','pa2 both conflict','undo'):
            assert 'CP63_MCU_ADC.epro2' in steps[name]
        for name in ('led confirmed','redo','reopen led','reprice200','bad file'):
            assert 'CP63_MCU_LED.epro2' in steps[name]
        for name,pin in [('pc4 conflict',7),('pa2 both conflict',3)]:
            assert f'U1.{pin} 冲突' in steps[name] and '确认生成' not in steps[name]
        assert '工程未通过核对' in steps['bad file']
        assert '移除 J5，新增 D1、R3' in steps['led preview']
        quotes = {}
        for name,qty,expected,n in [('ADC',100,97000,4),('LED',100,85300,5),('LED',200,147400,5)]:
            raw = (root/f'CP63_MCU_{name}.epro2').read_bytes()
            project = check63.rpc('open',archive=base64.b64encode(raw).decode(),boards=qty)['project']
            q = project['quote']
            assert not project['release'] and q['boardQuote']=='INCOMPLETE' and q['verifiedSavings'] is None
            assert q['fullTotal'] is None and not q['allowPurchase'] and len(q['missing'])==n
            assert (q['boards'],q['currency'],q['unitScale'],q['pricedSubtotal']) == (qty,'USD',10000,expected)
            amount = f'{expected/10000:.4f}'
            step = 'reprice200' if qty==200 else name.lower()+' confirmed'
            assert f'{qty} 套 · 已计价小计 {amount} USD' in steps[step]
            quotes[f'{name}_{qty}'] = dict(file=project['file'],sha256=project['sha256'],counts=project['counts'],
                partialUSD=amount,missing=sorted(q['missing']),boardQuote=q['boardQuote'],verifiedSavings=None)
            if name=='LED' and qty==100 and geometry:
                geometry.write_text(json.dumps(project['geometry']),'utf8')
        assert quotes['LED_100']['sha256']==quotes['LED_200']['sha256']
        native = root/'native'
        dates, reports = {}, {}
        for name in ('schematic','pcb','schematic_drc','drc1','closed','reopened','drc_after'):
            with pymupdf.open(native/(name+'.pdf')) as doc:
                meta=doc.metadata
                assert meta['title'].startswith('CP63_MCU_LED |') and meta['title'].endswith('V4.1.128')
                dates[name]=datetime.strptime(meta['creationDate'],"D:%Y%m%d%H%M%S+00'00'").replace(
                    tzinfo=timezone.utc).astimezone(TZ).isoformat()
                text=''.join(''.join(pg.get_text().split()) for pg in doc)
                if name=='schematic_drc':
                    assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0' in text
                if name in ('drc1','drc_after'):
                    m=re.search(r'DRC检查完成，未发现问题检查项126项检查用时[0-9:]+检查时间(\d{4}-\d\d-\d\d)(\d\d:\d\d:\d\d)',text)
                    assert m and all(t in text for t in ('网络(9)','飞线(0)','全部(0)'))
                    reports[name]=dict(time=m[1]+'T'+m[2]+'+08:00',checks=126,issues=0,nets=9,airwires=0)
        assert reports['drc1']['time'] <= dates['drc1'] < dates['closed'] < dates['reopened'] < reports['drc_after']['time'] <= dates['drc_after']
        shots={k:digest(root/'shots'/('11_net_'+k+'.png')) for k in NETS}
        assert len(set(shots.values()))==1
        return dict(stage='S61-S63',status='PARTIAL',release=False,returnSHA256=PIN,
            offline='MATCH',downloads='MATCH',quotes=quotes,focusShots=shots,focusBrowser='PENDING_DISTINCT_VIEWS',
            native=dict(project='CP63_MCU_LED',version='4.1.128',structure='MATCH',enet='MATCH',gndLayers=[1,2],
                schematicIssues=0,pcb=reports,pdfCreated=dates,
                visualReview='Human-readable tab strip reviewed separately: drc1 both, closed start only, reopened both.',
                files={f.name:digest(f) for f in sorted(native.iterdir())}))


if __name__=='__main__':
    if len(sys.argv) not in (2,3):
        raise SystemExit('review63.py Muse_return_S63.zip [geometry.json]')
    print(json.dumps(review(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)==3 else None),indent=2))
