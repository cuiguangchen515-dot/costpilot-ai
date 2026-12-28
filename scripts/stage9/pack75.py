"""Build offline S75 packages on the original S72 closeout."""
import sys
import zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pack66 import write,sha

PIN = '4517d723af910d194bf8ae40c9c9701182694f01740a5d538f75d85a404f00be'


def package(source,target,dev=None):
    if sha(source.read_bytes()) != PIN:
        raise ValueError('Expected original CostPilot_S72_Closeout.zip')
    with zipfile.ZipFile(source) as z:
        old = {k:z.read(k) for k in z.namelist()}
    files = {k:v for k,v in old.items() if k.startswith(('brain/','web/','refs99/','scripts/'))
             and not k.endswith(('.cjs','.md')) and not k.startswith(('scripts/stage9/live',
             'scripts/stage9/mini','scripts/stage9/close','scripts/stage9/pack'))}
    files['LICENSE'] = old['LICENSE']
    for k in ('brain/active60.py','brain/mcu63.py','brain/layout66.py','brain/sheet18.py',
              'scripts/stage9/accept75.py','scripts/stage9/check75.py','web/studio.css','web/studio.js',
              'web/NOTICE.txt','web/index.html'):
        files[k] = (ROOT/k).read_bytes()
    files['run.py'] = (ROOT/'scripts/stage9/mini75.py').read_bytes()
    files['00_START.md'] = (ROOT/'docs/S73_S74_S75.md').read_bytes()
    assert 'brain/OFFLINE_ONLY' in files and b'iv75-canvas' in files['web/studio.js']
    assert b'iv75-canvas.z8' in files['web/studio.css']
    assert all(not k.endswith(('.bundle','.env')) for k in files)
    write(files,target,1000000)
    if dev:
        files = {**{k:v for k,v in old.items() if k not in ('S72_close.bundle','SHA256SUMS')},**files}
        for k in ('docs/S75_DEVELOPMENT.md','docs/S73_S74_S75.md','docs/V1_RELEASE.md',
                  'scripts/stage9/mini75.py','scripts/stage9/pack75.py','scripts/stage9/ui75.cjs',
                  'scripts/stage9/ui66.cjs'):
            files[k] = (ROOT/k).read_bytes()
        for f in (ROOT/'frontend/src/studio').rglob('*'):
            if f.suffix in ('.ts','.tsx','.css','.json','.html'):
                files[f.relative_to(ROOT).as_posix()] = f.read_bytes()
        files['S75_delta.bundle'] = (target.parent/'S75_delta.bundle').read_bytes()
        files['00_START.md'] = files['docs/S75_DEVELOPMENT.md']
        write(files,dev,1000000)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Disable -O')
    package(*map(Path,sys.argv[1:]))
