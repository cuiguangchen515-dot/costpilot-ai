"""Replay the two pinned S69 Muse returns offline. No code from the returns is run."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
import check69
import review69

R1 = 'eb7458f1ac450929db295e4bdf1f26798d2d435dfd99cfaf1b8057284b3c2bc7'
BOARD = '3b413fb2a85750b7bcdda1e146656a522a2a222c3359b9753098b83ade407385'
STEPS = ['before','cleared','demo','cleared_demo','final']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replay(first, second):
    if sha(second.read_bytes()) != R1:
        raise ValueError('Expected original Muse_return_S69_R1.zip')
    initial = review69.review(first)
    with zipfile.ZipFile(second) as z, tempfile.TemporaryDirectory() as tmp:
        def read(name):
            return z.read('costpilot-s69r1-return/'+name)
        def text(name):
            return read(name).decode('utf-8-sig')
        assert z.testzip() is None and sum(not i.is_dir() for i in z.infolist()) == 17
        log = text('workbench.log')
        assert 'MATCH 95 files | release=false' in text('test.log')
        assert 'S68/69 MATCH' in text('test.log') and 'offline | release=false' in text('serve.log')
        assert 'same tab, no refresh, no tab switch, quantity stayed 100' in log
        assert 'no timeout/retry in final run' in log
        files = re.findall(r'^file: (.+)$',log,re.M)
        assert len(files)==4 and files[0]==files[1]==files[3] and files[0].endswith('/CP66_MCU_4L.epro2')
        assert files[2].endswith('/DEMO.csv')
        assert re.findall(r'^shot (\w+):',log,re.M) == STEPS
        actions = [line.split(':',1)[0] if line.startswith('shot ') else line
                   for line in log.splitlines() if line.startswith(('clicked: 重开 CP66','shot '))]
        assert actions==['clicked: 重开 CP66','shot before','clicked: 重开 CP66','shot cleared',
                         'shot demo','clicked: 重开 CP66','shot cleared_demo','shot final']
        screens, panels = {}, {}
        for name in STEPS:
            img = read('shots/'+name+'.png')
            assert img.startswith(b'\x89PNG\r\n\x1a\n')
            screens[name] = sha(img)
            page = text('shots/'+name+'.txt')
            assert 'S69 R1' in page and 'CP66_MCU_4L.epro2' in page
            panels[name] = page.split('品牌与替代料 · 100 套',1)[1].split('查看历史核价',1)[0]
        assert '32.9500 USD' in panels['before'] and '候选清单' in panels['before']
        assert '38.5200 CNY' in panels['demo'] and '模拟测试' in panels['demo']
        for name in ['cleared','cleared_demo']:
            assert '核对品牌与用料' in panels[name]
            assert not any(s in panels[name] for s in ('USD','CNY','导出核价报告','导出复核 BOM','候选清单','重新加载公开参考价'))
        assert '33.6600 USD' in panels['final'] and '导出核价报告' in panels['final']
        assert not any(s in panels['final'] for s in ('候选清单','CNY','模拟测试'))
        paths = [Path(tmp)/k for k in ('board.epro2','report.json','review.csv')]
        for path in paths:
            path.write_bytes(read(path.name))
        assert sha(read('board.epro2')) == BOARD
        d = check69.verify(*paths)
        assert d['sha256']==BOARD and d['boards']==100 and d['book']['mode']=='REFERENCE'
        original = d['options'][0]
        assert json.loads(text('report.json'))['selected']==original['id']=='C23162_C2846678'
        assert original['amount']==336600 and not original['changes'] and len(original['rows'])==11
        assert d['boardQuote']=='INCOMPLETE' and d['verifiedSavings'] is None and d['release'] is False
        assert 'REFERENCE C23162_C2846678 amount10000= 336600 release=false' in text('check.log')
        return dict(stage='S67-S69',scope='CP66_4L_WORKBENCH',status='PASS',
                    firstReturn=initial['inputSHA256'],firstReopen=initial['firstReopen'],
                    r1Return=R1,projectSHA256=BOARD,boards=100,mode='REFERENCE',
                    browser=log.splitlines()[0].split(': ',1)[1],screens=screens,
                    distinctScreens=len(set(screens.values())),sameFileOpens=3,
                    publicReset=True,demoReset=True,wrongInputBeforeFinalRun=True,
                    finalUSD10000=original['amount'],selected=original['id'],
                    boardQuote=d['boardQuote'],verifiedSavings=None,release=False)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('Use Python without -O: close69.py Muse_return_S69.zip Muse_return_S69_R1.zip')
    record = replay(*map(Path,sys.argv[1:]))
    assert record == json.loads((ROOT/'evidence99/close69.json').read_text('utf-8'))
    print('S69 MATCH | CP66 4L | both quote resets | original 33.6600 USD | release=false')
