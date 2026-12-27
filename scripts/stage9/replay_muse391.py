"""Offline review of the original S39.1 delivery. Run from a fresh Python process."""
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

SENT = 'f91d45ec2cee654284380535bad348d17c66d65c4c9e0f7945dd4c139a635342'
RETURN = 'a4b3ab629ffb32d131d24afbdd7235d69509f818b676ff3c83aca978ccb0f817'
OLD = 'CP33_FVL_Y.epro2'
NEW = 'CP39_FVL_H_G.epro2'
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
    def page(i):
        name, = [n for n in z.namelist() if n.startswith(f'workbench/{i:02}_') and n.endswith('.txt')]
        assert name[:-4]+'.png' in z.namelist()
        return z.read(name).decode()

    summary = json.loads(z.read('workbench/checks.json'))
    assert summary == json.loads(z.read('workbench/run-stdout.txt'))
    assert summary['passed'] and len(summary['checks']) == 69
    assert all(v is True for v in summary['checks'].values())
    pages = {i: page(i) for i in range(1,22)}
    for step in [3,5,7,9]:
        assert '确认应用此方案' not in pages[step] and '已计价小计' not in pages[step]
    assert '16.67%' in pages[2] and '10 个在用或候选料号' in pages[2]
    assert '未找到覆盖所有位号的纯国产方案' in pages[6] and '确认应用此方案' not in pages[6]
    assert '电阻最低额定电压 75 V' in pages[8] and '方案含 50 V' in pages[10]
    assert 'C98220 → C115324' in pages[11] and 'C98220 → C2906982' in pages[12]
    assert '参考小计增加 0.5800 USD' in pages[12]
    assert OLD in pages[13] and '2.3300 USD' in pages[13] and NEW in pages[14]
    assert OLD in pages[17] and '16.67%' in pages[17]
    assert NEW in pages[18] and '50.00%' in pages[18] and NEW not in pages[19]
    assert NEW in pages[20] and digest(z.read(NEW)) in pages[21]
    codes = dict(R11='C115324',R21='C115324',R23='C115324',R31='C286581',C11='C285099',D31='C2286')
    codes.update({f'J{i}':'UNBOUND' for i in range(1,7)})
    for step in [15,21]:
        for ref, sku in codes.items():
            assert re.search('^'+ref+r'[^\n]*\s'+sku+'$', pages[step], re.M), (step,ref)
    png = [n for n in z.namelist() if n.endswith('.png')]
    for n in png:
        with Image.open(io.BytesIO(z.read(n))) as im:
            assert im.format == 'PNG'
            im.verify()
    return dict(museChecks=69,pngVerified=len(png),steps=21), pages


def drc(z):
    timeline = {}
    for name in ['open','schematic-drc','drc1','closed','reopened','drc2']:
        with pymupdf.open(stream=z.read('native/'+name+'.pdf'),filetype='pdf') as pdf:
            text = ''.join(''.join(p.get_text().split()) for p in pdf)
            timeline[name] = pdf.metadata['creationDate']
        if name in ('open','schematic-drc','closed'):
            assert Path(NEW).stem in text
        if name == 'schematic-drc':
            assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0' in text
        if name == 'closed':
            assert '开始页工程基础属性' in text
        if name in ('reopened','drc2'):
            assert 'CP39_FVL_H' in text and '飞线(0)' in text and '网络(7)' in text
        if name == 'drc1':
            assert all(v in text for v in ['焊盘(24)','铺铜区域(2)','元件(12)'])
            assert '飞线(' not in text
        if name.startswith('drc'):
            assert 'DRC检查完成，未发现问题检查项126项' in text and '全部(0)' in text
            assert '检查时间2026-12-26'+{'drc1':'11:47:02','drc2':'11:48:40'}[name] in text
    assert list(timeline.values()) == sorted(set(timeline.values()))
    return dict(pdfCreated=timeline,schematicIssues=0,rounds=[
        dict(time='11:47:02',checks=126,issues=0,unrouted=None),
        dict(time='11:48:40',checks=126,issues=0,unrouted=0)],
        tabEvidence='PCB reopen shown. Schematic reopen not shown.')


def pricing(rpc, project, pages):
    runs = []
    for step, mode, count, eligible, cost, mainland in [
        (4,'cost',100,24,21000,2), (6,'strict',100,0,None,None),
        (8,'reliability',100,18,26800,1), (10,'domestic',100,24,23300,6),
        (11,'domestic',700,24,154700,6), (12,'domestic',701,18,201800,6)]:
        response = rpc(project,mode=mode,count=count)
        report = response['report']
        assert report['boards']==count and report['unitScale']==10000 and report['currency']=='USD'
        assert report['verifiedSavings'] is None and report['status']=='INCOMPLETE'
        assert not report['release'] and not report['allowPurchase']
        row, = report['books']
        w = row['winner']
        assert row['eligible']==eligible
        if mode=='strict':
            assert w is None and row['decision']=='ORIGIN_BLOCKED'
            assert rpc(project,mode=mode,confirm=response['ticket'],vendor='LCSC')['status']=='BLOCKED'
            runs.append(dict(mode=mode,boards=count,decision='ORIGIN_BLOCKED'))
            continue
        assert w['origin']['mainland']==mainland and w['origin']['unknown']==6
        assert w['total']['pricedSubtotal']==cost
        base = row['baseline']['pricedSubtotal']
        assert f'{base/10000:.4f} → {cost/10000:.4f} USD' in pages[step]
        assert f'可比 {eligible} / 24 组' in pages[step]
        for total in (row['baseline'],w['total']):
            lines=total['lines']
            assert lines['UNBOUND']['subtotal'] is None and total['fullTotal'] is None
            assert sum(v['orderQty']*v['unit'] for k,v in lines.items() if k!='UNBOUND')==total['pricedSubtotal']
        if mode=='domestic':
            assert row['book']['prices']['C115324']['stockSnapshot']==2100
            assert ('C115324' if count<=700 else 'C2906982') in w['total']['lines']
        runs.append(dict(mode=mode,boards=count,eligible=eligible,mainland=mainland,
                         beforeUSD=f'{base/10000:.4f}',afterUSD=f'{cost/10000:.4f}',spec=w['spec']))
    return runs


def review(sent, z, tmp):
    # Only the pinned original development delivery supplies code. Never run return scripts.
    root = tmp/'original'
    sent.extractall(root)
    test = subprocess.run([sys.executable,'-I','-B','run.py','test'],cwd=root,
                          capture_output=True,check=True)
    assert b'MATCH 84 files' in test.stdout
    sys.path[:0] = [str(root/'scripts/stage9'),str(root/'brain')]
    from check391 import check, m, rpc
    from reentry22 import normalized
    evidence = tmp/'evidence'
    for n in [OLD,NEW,COMPARE,RECEIPT,'S39_'+NEW+'_origin.json']:
        assert z.read(n) == z.read('workbench/downloads/'+n)
        z.extract(n,evidence)
    for n in ['before.epro2','after.epro2','schematic.enet','pcb.enet']:
        z.extract('native/'+n,evidence)
    with redirect_stdout(sys.stderr):
        check(evidence)
    spec = dict(lanes='FVL',family='H',limit='C286581')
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
    before = m.recover(base64.b64encode(z.read(OLD)).decode())
    after = m.recover(base64.b64encode(z.read(NEW)).decode())
    assert before['origin']['mainland']==2 and after['origin']['mainland']==6
    assert after['origin']['unknown']==6 and not after['origin']['allMainland']
    web, pages = browser(z)
    return dict(sentSHA256=SENT,returnSHA256=RETURN,files=len(z.namelist()),manifest=84,
                project=NEW,projectSHA256=digest(z.read(NEW)),browser=web,native=drc(z),
                scenarios=pricing(rpc,before,pages),pins=24,nets=7,gndLayers=[1,2],
                unbound=6,status='INCOMPLETE',verifiedSavings=None,release=False)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('python -B replay_muse391.py CostPilot_S39_1_Muse.zip Muse_return_S39_1.zip')
    with locked(sys.argv[1],SENT) as sent, locked(sys.argv[2],RETURN) as returned, tempfile.TemporaryDirectory() as tmp:
        result = review(sent,returned,Path(tmp))
        print(json.dumps(result,indent=2))
