"""Build S78 from the archived S75 closeout, fresh studio assets and S78 Git delta."""
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pack66 import sha, write


def package(previous,out):
    assert sha(previous.read_bytes())=='6de69e548a79a73a70d21c95bebc79aabff2fdfb50d168826b7e7a6258ceed2a'
    with zipfile.ZipFile(previous) as z:
        files={k:z.read(k) for k in z.namelist() if k not in ('S75_close.bundle','SHA256SUMS')}
    for k in ['brain/studio.py','brain/dialog72.py','brain/compare78.py','web/studio.js','web/studio.css',
              'scripts/stage9/check78.py','scripts/stage9/accept78.py']:
        files[k]=(ROOT/k).read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini78.py').read_bytes()
    files['00_START.md']=(ROOT/'docs/S76_S77_S78.md').read_bytes()
    assert all(k in files for k in ['brain/BANK30_ONLY','brain/OFFLINE_ONLY','samples/four.epro2'])
    assert b'compare78' in files['web/studio.js'] and b'S78' in files['web/studio.js']
    assert b'p78-pass' in files['web/studio.css']
    muse={k:v for k,v in files.items() if k.startswith(('brain/','web/','refs99/')) or
          k in ('LICENSE','00_START.md','run.py','samples/four.epro2') or
          (k.startswith('scripts/') and (not k.startswith('scripts/stage9/') or
           Path(k).name.startswith(('accept','check','response75'))))}
    write(muse,out/'CostPilot_S78_Muse.zip',1000000)
    for k in ['scripts/stage9/mini78.py','scripts/stage9/pack78.py','scripts/stage9/ui78.cjs',
              'docs/S76_S77_S78.md','docs/S78_DEVELOPMENT.md','docs/V1_RELEASE.md',
              'evidence99/development78.json','frontend/src/studio/Studio.tsx',
              'frontend/src/studio/Parts69.tsx','frontend/src/studio/parts69.css',
              'frontend/src/studio/routes66.css']:
        files[k]=(ROOT/k).read_bytes()
    files['S78_delta.bundle']=(out/'S78_delta.bundle').read_bytes()
    write(files,out/'CostPilot_S78_Development.zip',1000000)


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('pack78.py CostPilot_S75_Closeout.zip output-directory-with-bundle')
    package(Path(sys.argv[1]),Path(sys.argv[2]))
