"""Replay the original S72 return offline. Visual findings are in S72_CLOSEOUT.md."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check72

PIN = '447b12a935d297af0a6754fbb8105421edd906ec7c1fd1d41a0f7a82849090b4'
PREFIX = 'costpilot-s72-return/'


def replay(source):
    if not __debug__:
        raise ValueError('Remove -O')
    if source.stat().st_size != 7269138 or sha256(source.read_bytes()).hexdigest() != PIN:
        raise ValueError('Expected original Muse_return_S72.zip')
    with ZipFile(source) as z, TemporaryDirectory() as tmp:
        files = [i.filename for i in z.infolist() if not i.is_dir()]
        assert z.testzip() is None and len(set(files)) == len(files) == 35

        def read(key):
            return z.read(PREFIX + key)

        tests = read('test.log').decode()
        for stage in (70, 71, 72):
            assert f'S{stage} MATCH |' in tests
        assert 'live calls 0' in tests
        log = read('workbench.log').decode()
        shots = re.findall(r'^shot (\w+)', log, re.M)
        assert len(shots) == len(set(shots)) == 25
        photos = [read(f'shots/{s}.png') for s in shots]
        assert len(set(photos)) == 25 and all(x.startswith(b'\x89PNG\r\n\x1a\n') for x in photos)
        assert log.strip().endswith('ALL FLOW DONE')
        for fact in ('step2 old confirm disabled after typing: true',
                     'step5 six-layer confirm state: absent',
                     'step5 after cancel state: 四层板 · 100 套',
                     'OK   mcu conflict U1.3', 'OK   mcu conflict U1.7',
                     'mcu after undo excerpt:', 'amp after undo excerpt:'):
            assert fact in log, fact
        history = re.findall(r'^(undo\d|redo\d) state: ([双四]层板 · \d+ 套)', log, re.M)
        assert history == [('undo1','四层板 · 200 套'), ('undo2','双层板 · 100 套'),
                           ('redo1','四层板 · 200 套'), ('redo2','四层板 · 100 套')]
        server = read('serve.log').decode()
        assert server.count('Traceback (most recent call last)') == server.count('BrokenPipeError:') == 1
        pairs = {}
        for key in ('two', 'four', 'quantity'):
            for ext in ('.epro2', '.json'):
                (Path(tmp) / (key + ext)).write_bytes(read(key + ext))
            dialog = json.loads(read(key + '.json'))['dialog72']
            assert all(t['provider'] == 'local' for t in dialog['turns'])
            assert dialog['release'] is False and dialog['verifiedSavings'] is None
            pairs[key] = {k: dialog[k] for k in ('variant', 'boards', 'referenceUSD10000', 'counts')}
            pairs[key]['sha256'] = sha256(read(key + '.epro2')).hexdigest()
        out = StringIO()
        with redirect_stdout(out):
            check72.verify(Path(tmp))
        assert out.getvalue().splitlines() == read('check.log').decode().splitlines()
        return dict(status='PASS_OFFLINE_BROWSER', release=False, liveDeepSeek='PENDING',
                    liveCalls=0, newNativeDRC='NOT_RUN', verifiedSavings=None,
                    returnSHA256=PIN, files=len(files), browser=log.splitlines()[0].split()[-1],
                    shots=shots, history=dict(history), exports=pairs,
                    observations=['BROKEN_PIPE_ON_RESPONSE_REQUEST_UNKNOWN',
                                  'HOVER_NOT_INDEPENDENTLY_VERIFIED'])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: close72.py Muse_return_S72.zip')
    result = replay(Path(sys.argv[1]))
    if result != json.loads((ROOT / 'evidence99/close72.json').read_bytes()):
        raise SystemExit('S72 EVIDENCE DRIFT')
    print('S72 MATCH | 3 exports | 25 screenshot files | 1 broken pipe | live pending | release=false')
