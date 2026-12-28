"""Rebuild S72 distributions using the exact offline S69 closeout as the base."""
import sys
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pack66 import sha,write

PIN='8fd5e99c4bf3ca9e76009ed0db57775c3045929f5cffa9a061b7822ebbcca7e8'


def package(source,target,dev=None):
    if sha(source.read_bytes())!=PIN:raise ValueError('Expected original CostPilot_S69_Closeout.zip')
    with zipfile.ZipFile(source) as z:
        files={k:z.read(k) for k in z.namelist() if k.startswith(('brain/','web/','refs99/','scripts/'))
               and not k.endswith('.cjs') and not k.startswith(('scripts/stage9/pack','scripts/stage9/mini',
                   'scripts/stage9/close','scripts/stage9/review'))}
        for k in z.namelist():
            if not k.startswith(('scripts/','frontend/','examples/','docs/','evidence99/')) and k not in (
                '00_START.md','run.py','SHA256SUMS','S69_close.bundle'):
                files[k]=z.read(k)
    for k in ['brain/dialog72.py','brain/studio.py','scripts/stage9/accept72.py',
              'scripts/stage9/check72.py','web/studio.css','web/studio.js','web/index.html','web/NOTICE.txt']:
        files[k]=(ROOT/k).read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini72.py').read_bytes()
    files['00_START.md']=(ROOT/'docs/S70_S71_S72.md').read_bytes()
    assert 'brain/OFFLINE_ONLY' in files and b'dialog72' in files['web/studio.js'] and b'd72-view' in files['web/studio.css']
    assert all(not k.endswith(('.bundle','.env')) for k in files)
    write(files,target,1000000)
    if dev:
        for k in ['frontend/build-studio.cjs','frontend/package-lock.json','frontend/package.json',
                  'frontend/tsconfig.json','frontend/tsconfig.node.json','docs/S70_S71_S72.md',
                  'docs/S72_DEVELOPMENT.md','docs/V1_RELEASE.md','docs/S69_CLOSEOUT.md',
                  'scripts/stage9/mini72.py','scripts/stage9/pack66.py','scripts/stage9/pack72.py',
                  'scripts/stage9/ui72.cjs','scripts/stage9/ui69.cjs','scripts/stage9/ui66.cjs',
                  'scripts/stage9/live72.py','brain/PROVIDER_GUIDE.md']:
            files[k]=(ROOT/k).read_bytes()
        for f in (ROOT/'frontend/src/studio').rglob('*'):
            if f.suffix in ('.ts','.tsx','.css','.html','.json'):
                files[f.relative_to(ROOT).as_posix()]=f.read_bytes()
        files['S72_delta.bundle']=(target.parent/'S72_delta.bundle').read_bytes()
        for pair in ('two','four','quantity'):
            for ext in ('.json','.epro2'):
                k='examples/'+pair+ext
                files[k]=(target.parent/k).read_bytes()
        write(files,dev,1500000)


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    package(*map(Path,sys.argv[1:]))
