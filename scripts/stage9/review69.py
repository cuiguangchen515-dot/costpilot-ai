"""Replay the first Muse S69 return. Never execute files from that archive."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
import accept69
import check69
import procure69

PIN = '01e2db11339aaf4237934919de7218f7a57f9e43cf029e17d9652f193e831219'


def review(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != PIN:
        raise ValueError('Expected the unmodified first Muse_return_S69.zip')
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        def read(name):
            return z.read('costpilot-s69-return/'+name)
        def local(name):
            f = Path(tmp)/name
            f.write_bytes(read(name))
            return f
        shots = [k for k in z.namelist() if k.endswith('.png')]
        assert z.testzip() is None and len(shots) == 16
        assert all(z.read(k).startswith(b'\x89PNG\r\n\x1a\n') for k in shots)
        board = local('board.epro2')
        raw = board.read_bytes()
        assert raw == read('after.epro2')
        demo = Path(tmp)/'DEMO.csv'
        demo.write_bytes(accept69.demo().encode())
        ref = check69.verify(board,local('report.json'),local('review.csv'))
        sim = check69.verify(board,local('demo.json'),local('demo_review.csv'),demo)
        assert local('quote_template.csv').read_text('utf-8-sig') == procure69.template(ref['parts']).replace('\r\n','\n')
        assert ref['boards'] == sim['boards'] == 100 and ref['file']=='CP66_MCU_4L.epro2'
        assert json.loads(read('report.json'))['selected']==ref['mainlandLowest']=='C2907034_C6119883'
        assert json.loads(read('demo.json'))['selected']=='C23162_C2846678'
        assert sim['book']['mode']=='DEMO' and sim['options'][0]['amount']==385200
        assert [v['amount'] for v in ref['options']] == [336600,328300,337800,329500,340600,332300]
        assert all(not x['release'] and x['verifiedSavings'] is None for x in (ref,sim))
        other=accept69.rpc({'archive':base64.b64encode(raw).decode()},200)['report']
        assert [other['options'][i]['amount'] for i in [0,3]] == [599600,585400]
        log = read('workbench.log').decode()
        assert 'ERR locator.click: Timeout 30000ms exceeded' in log
        assert 'reopen recalc 33.6600: true' in log and 'export report enabled: no btn' in log
        return dict(inputSHA256=PIN,projectSHA256=ref['sha256'],identicalExports=True,
                    screenshotCount=len(shots),templateMatch=True,reference100USD10000=[336600,329500],
                    reference200USD10000=[599600,585400],demo100CNY10000=385200,
                    firstReopen='TIMEOUT',retry='RECALCULATED',r1Browser='PENDING_MUSE',
                    boardQuote='INCOMPLETE',verifiedSavings=None,release=False)


if __name__=='__main__':
    if not __debug__:raise SystemExit('Use Python without -O')
    print(json.dumps(review(Path(sys.argv[1])), indent=2))
