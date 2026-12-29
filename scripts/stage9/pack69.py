"""Make offline S69 distributions. Reuse the verified CP66 runtime only."""
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pack66 import sha, write
PIN = '4f63fe0a503fb68b8df84e7f76bec694707e606314325d5241cc1e80dd7a6027'


def package(previous, target, dev=None):
    if sha(previous.read_bytes()) != PIN:
        raise ValueError('Use original CP66 Muse build')
    with zipfile.ZipFile(previous) as z:
        files={k:z.read(k) for k in z.namelist() if k not in ('SHA256SUMS','run.py','00_START.md')}
    for k in ['brain/studio.py','brain/catalog69.py','brain/procure69.py',
              'scripts/stage9/accept69.py','scripts/stage9/check69.py',
              'web/studio.js','web/studio.css','web/index.html','web/NOTICE.txt']:
        files[k]=(ROOT/k).read_bytes()
    assert b'parts69' in files['web/studio.js'] and b'p69-grid' in files['web/studio.css']
    files['run.py']=(ROOT/'scripts/stage9/mini69.py').read_bytes()
    files['00_START.md']=(ROOT/'docs/S67_S68_S69.md').read_bytes()
    for name in ('DEMO.csv','BAD_TAX.csv','PARTIAL.csv'):
        files['examples/'+name]=(target.parent/'examples'/name).read_bytes()
    write(files,target,1000000)
    if not dev:return
    for k in ('frontend/build-studio.cjs','frontend/package-lock.json','frontend/package.json',
              'frontend/tsconfig.json','frontend/tsconfig.node.json','scripts/stage9/mini69.py',
              'scripts/stage9/pack66.py','scripts/stage9/pack69.py','scripts/stage9/ui69.cjs',
              'scripts/stage9/ui66.cjs','docs/S69_DEVELOPMENT.md','docs/S67_S68_S69.md','docs/V1_RELEASE.md'):
        files[k]=(ROOT/k).read_bytes()
    for f in (ROOT/'frontend/src/studio').rglob('*'):
        if f.suffix in ('.ts','.tsx','.css','.html','.json'):
            files[f.relative_to(ROOT).as_posix()]=f.read_bytes()
    for k in ['S69_delta.bundle','examples/CP66_MCU_4L.epro2','examples/review.csv','examples/report.json',
              'examples/demo_review.csv','examples/demo.json','examples/template.csv']:
        files[k]=(target.parent/k).read_bytes()
    write(files,dev,1800000)


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    package(*map(Path,sys.argv[1:]))
