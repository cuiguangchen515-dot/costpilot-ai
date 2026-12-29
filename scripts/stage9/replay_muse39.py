"""Offline review of the original S39 delivery. Run from a fresh Python process."""
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import pymupdf
from PIL import Image

SENT = '6c69415a1bf964f20deb62b3fce61867fb4a49e6f587e0b370cf50df430c850a'
RETURN = 'da90f26c5c2ed5a1f07c688365f7f0ef56db9c1a38d7abfcccd542aeca2a37bb'
OLD = 'CP33_FVL_Y.epro2'
NEW = 'CP39_FVL_U_K.epro2'
COMPARE = 'S39_' + OLD + '_comparison.json'
RECEIPT = 'S39_' + NEW + '_receipt.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def locked(path, expected):
    data = Path(path).read_bytes()
    if digest(data) != expected:
        raise ValueError('Wrong archive or revision: ' + Path(path).name)
    archive = ZipFile(io.BytesIO(data))
    assert archive.testzip() is None
    assert len(archive.namelist()) == len(set(archive.namelist()))
    return archive


def browser(z):
    def page(step):
        key, = [n for n in z.namelist() if n.startswith('workbench/'+step+'_') and n.endswith('.txt')]
        return z.read(key).decode()

    first = json.loads(z.read('workbench/run-stdout.txt'))
    last = json.loads(z.read('workbench/checks.json'))
    assert set(first['checks']) == set(last['checks']) and len(last['checks']) == 40
    missed = sorted(k for k, v in first['checks'].items() if not v)
    assert missed == ['5_modify_C11_still_C327204', '5_modify_R_back_C98220']
    assert not first['passed'] and last['passed'] and all(v is True for v in last['checks'].values())
    fix = json.loads(z.read('workbench/step5_fix.json'))
    assert any(d['open'] and '查看 BOM' in d['summary'] for d in fix['details'])
    assert '6 个未绑定' in page('02') and '7 个在用或候选料号' in page('02')
    assert OLD in page('03') and '2.7600 → 2.1100 USD' in page('03')
    assert OLD in page('05') and '4.7000 CNY' in page('05')
    assert '5.3000 CNY' in page('05') and '可比 4 / 8 组' in page('05').split('TEST-B')[-1]
    assert '报价无效' in page('07') and '确认应用此方案' not in page('07')
    assert '-0.6500' in page('12') and '现版已是最低小计' in page('13')
    assert OLD in page('14') and NEW in page('15') and NEW not in page('16')
    assert NEW in page('17') and 'V1' in page('18') and digest(z.read(NEW)) in page('18')
    assert 'CP39_FVL_Y_K.epro2' in page('20c')
    for step, code in [('11','C25804'), ('20c','C98220')]:
        for ref in ['R11','R21','R23','C11']:
            sku = 'C327204' if ref == 'C11' else code
            assert re.search('^'+ref+r'[^\n]*\s'+sku+'$', page(step), re.M)
    dom, = [json.loads(v.split('=',1)[1]) for v in last['notes'] if v.startswith('s36 dom=')]
    assert dom['role']=='alert' and dom['testid']=='quote-error' and dom['alertCount']==1
    assert '导出核价记录' not in dom['buttons'] and '核价失败' in page('23') and '核价失败' not in page('24')
    png = [n for n in z.namelist() if n.endswith('.png')]
    for n in png:
        with Image.open(io.BytesIO(z.read(n))) as im:
            assert im.format == 'PNG'
            im.verify()
    return dict(initial=38, retested=missed, final=40, pngVerified=len(png))


def drc(z):
    timeline = {}
    for name in ['open','schematic-drc','drc1','closed','reopened','drc2']:
        with pymupdf.open(stream=z.read('native/'+name+'.pdf'),filetype='pdf') as pdf:
            text = ''.join(''.join(p.get_text().split()) for p in pdf)
            timeline[name] = pdf.metadata['creationDate']
        if name.startswith('drc'):
            for word in ['CP39','网络(7)','飞线(0)','DRC检查完成，未发现问题检查项126项','全部(0)']:
                assert word in text, (name, word)
            assert '检查时间2026-12-26'+{'drc1':'10:12:49','drc2':'10:14:42'}[name] in text
        else:
            assert Path(NEW).stem in text
            if name == 'schematic-drc':
                assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0' in text
            else:
                assert ('1.'+Path(NEW).stem in text) == (name == 'closed')
    assert list(timeline.values()) == sorted(set(timeline.values()))
    return dict(pdfCreated=timeline, schematicIssues=0, rounds=[
        dict(time=t, checks=126, issues=0, unrouted=0) for t in ['10:12:49','10:14:42']],
        tabEvidence='Review closed.pdf and drc2.pdf visually together, see S39_CLOSEOUT.md')


def review(sent, z, tmp):
    # Only the pinned original development delivery supplies code. Never run return scripts.
    root = tmp/'original'
    sent.extractall(root)
    test = subprocess.run([sys.executable,'-I','-B','run.py','test'],cwd=root,
                          capture_output=True,check=True)
    assert b'MATCH 84 files' in test.stdout
    sys.path[:0] = [str(root/'scripts/stage9'),str(root/'brain')]
    from check39 import check, m, rpc
    from reentry22 import normalized
    evidence = tmp/'evidence'
    for n in [OLD,NEW,COMPARE,RECEIPT]:
        assert z.read(n) == z.read('workbench/downloads/'+n)
        z.extract(n,evidence)
    for n in ['before.epro2','after.epro2','schematic.enet','pcb.enet']:
        z.extract('native/'+n,evidence)
    with redirect_stdout(sys.stderr):
        check(evidence)
    spec = dict(lanes='FVL',family='U',cap='C327204')
    expected = m.contract(spec)[0]
    assert len(expected)==24 and len(set(expected.values()))==7
    for n in [NEW,'native/before.epro2','native/after.epro2']:
        docs = m.c.docs(evidence/n)
        assert normalized(docs) == normalized(m.compose(spec))
        pcb = m.c.bridge.pcb_of(docs)
        assert m.c.pin_map(pcb)==expected
        fills = m.items(pcb,'POURED')
        if n.endswith('after.epro2'):
            areas = dict(m.items(pcb,'POUR'))
            ids = [json.loads(k)[1] for k,v in fills if v['pourFill']]
            assert {areas[k]['layerId'] for k in ids if areas[k]['netName']=='GND'} == {1,2}
        else:
            assert not fills
    public = json.loads(z.read(COMPARE))
    book, = public['books']
    assert public['boards']==100 and public['unitScale']==10000 and book['eligible']==8
    assert public['verifiedSavings'] is None and public['status']=='INCOMPLETE'
    assert not public['allowPurchase'] and not public['release']
    for total, cost in [(book['baseline'],27600),(book['winner']['total'],21100)]:
        lines = total['lines']
        assert lines['UNBOUND']['refs']==['J'+str(i) for i in range(1,7)]
        assert lines['UNBOUND']['subtotal'] is None and total['fullTotal'] is None
        assert sum(row['orderQty']*row['unit'] for k,row in lines.items() if k!='UNBOUND')==cost==total['pricedSubtotal']
    a = m.recover(base64.b64encode(z.read(OLD)).decode())
    files = [dict(format='csv',text=sent.read('cases/TEST_'+v+'.csv').decode()) for v in 'AB']
    books = rpc(a,files)['report']['books']
    results = {b['book']['vendor']:[b['eligible'],b['winner']['total']['pricedSubtotal']] for b in books}
    assert results == {'TEST-A':[8,47000],'TEST-B':[4,53000]}
    assert next(b for b in books if b['book']['vendor']=='TEST-B')['book']['prices']['C327204']['stockSnapshot']==0
    return dict(sentSHA256=SENT,returnSHA256=RETURN,files=len(z.namelist()),manifest=84,
                project=NEW,projectSHA256=digest(z.read(NEW)),browser=browser(z),native=drc(z),
                pins=24,nets=7,gndLayers=[1,2],boards=100,partialUSD=['2.7600','2.1100'],
                syntheticEligibleAndCNYx10000=results,unbound=6,status='INCOMPLETE',
                verifiedSavings=None,release=False,brandSupplement='NOT_IN_THIS_RETURN')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('python -B replay_muse39.py CostPilot_S39_Muse.zip Muse_return_S37_S38_S39.zip')
    with locked(sys.argv[1],SENT) as sent, locked(sys.argv[2],RETURN) as returned, tempfile.TemporaryDirectory() as tmp:
        result = review(sent,returned,Path(tmp))
        print(json.dumps(result,indent=2))
