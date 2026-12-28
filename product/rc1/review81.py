"""Audit one archived S81 return against the original Muse kit. No code from the return runs."""
import collections
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import struct
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
KIT = '071eba4a333a595d589a1d37b754e37bd5b2a6aefb0ceb1e6c686463eb9578e1'
RC = 'bf1f2cfee6bcd9453837b2a554850ede7263e8a0c0556ee12952d6d68873a31f'
RETURN = '0b1aaa3ee3dcfaac4d9db7669e8666e6b0c3d80e971b625c91fe305cb6a578e3'
NAME = 'CostPilot_AI_v1.0_RC1_Windows.zip'
BASE = 'costpilot-s81-return/'
FILES = 'adc.epro2 adc.json led.epro2 led-design.json led.json led.csv reopened.epro2 reopened.json led200.epro2 led200.json'.split()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError('Unexpected input: '+path.name)
    return zipfile.ZipFile(io.BytesIO(data))


def audit(kit, source):
    if not __debug__ or sys.version_info < (3,11):
        raise SystemExit('Use Python 3.11+ without -O')
    with pinned(source, RETURN) as z, pinned(kit, KIT) as k, tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        assert z.testzip() is None and k.testzip() is None
        entries = [i.filename for i in z.infolist() if not i.is_dir()]
        assert len(entries) == len(set(entries)) == 47
        logs = {s:z.read(BASE+s).decode() for s in ('install.log','selfcheck.log','workbench.log','exports.log','notes.md')}
        assert 'CANDIDATE MATCH '+RC+' 94 files including manifest' in logs['install.log']
        assert 'RC1 SELF-CHECK MATCH' in logs['selfcheck.log']
        assert 'Windows 双击未验' in logs['notes.md'] and '嘉立创原生验收按任务不做，记 NOT_RUN' in logs['notes.md']
        ui = logs['workbench.log']
        assert len(re.findall('^PASS ',ui,re.M)) == 23 and 'CONSOLE []' in ui and 'FAIL' not in ui
        items = re.findall(r'^DOWNLOAD .*? -> (\S+) suggested=\S+ bytes=(\d+)',ui,re.M)
        assert sorted(n for n,_ in items) == sorted(FILES)
        out = work/'exports'
        out.mkdir()
        exports = {}
        for n,size in items:
            data = z.read(BASE+'exports/'+n)
            assert len(data) == int(size)
            exports[n] = sha(data)
            (out/n).write_bytes(data)
        assert exports == json.loads((ROOT/'evidence99/review78.json').read_bytes())['exports']
        frames = collections.defaultdict(list)
        dims = collections.Counter()
        for name in sorted(entries):
            if name.endswith('.png'):
                data = z.read(name)
                assert data[:8] == b'\x89PNG\r\n\x1a\n'
                dims['%dx%d'%struct.unpack('>II',data[16:24])] += 1
                frames[sha(data)].append(Path(name).name.split('-')[0])
        pairs = sorted(ids for ids in frames.values() if len(ids)>1)
        assert dims == {'1440x1000':30,'390x844':2} and pairs == [['08','10'],['25','26']]
        assert sha(k.read(NAME)) == RC
        k.extractall(work)
        with zipfile.ZipFile(work/NAME) as rc:
            rc.extractall(work)
        output = io.StringIO()
        args, paths = sys.argv, sys.path[:]
        try:
            sys.argv = ['verify81.py',str(work/'CostPilot'),str(out)]
            with contextlib.redirect_stdout(output):
                runpy.run_path(str(work/'verify81.py'), run_name='__main__')
        finally:
            sys.argv, sys.path[:] = args, paths
        lines = output.getvalue().splitlines()
        assert lines == logs['exports.log'].splitlines() and 'RC1 EXPORT CHECK MATCH | release=false' in lines
        return dict(stage='S81',version='1.0.0-rc.1',release=False,source=RETURN,kit=KIT,candidate=RC,
                    entries=len(entries),exports=exports,replay=lines,identicalToS78Exports=True,
                    museLinux={'loggedPass':23,'screenshots':dims,'distinct':len(frames),'identicalPairs':pairs},
                    manualReview={'workbenchFullDrawings':'INCOMPLETE','narrowFocus':'VISIBLE','quantityMismatch':'VISIBLE'},
                    windowsDoubleClick='NOT_RUN',freshNative='NOT_RUN',boardQuote='INCOMPLETE',verifiedSavings=None)


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('review81.py CostPilot_S81_Muse.zip Muse_return_S81.zip')
    result = audit(*map(Path,sys.argv[1:]))
    assert result == json.loads((ROOT/'evidence99/review81.json').read_bytes())
    print('S81 REVIEW MATCH | 10 exports | Windows + full drawings + native pending | release=false')
