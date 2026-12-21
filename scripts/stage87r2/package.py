"""Package only the ADC6 comparison data and reader, no project or other user files."""
import json
import shutil
import sys
import zipfile
from pathlib import Path
from review import review, read, sha, check


def pack(original, kit, ret, out, archive):
    report = review(original, kit, ret)
    here = Path(__file__).resolve().parent
    check(not archive.exists(), 'EXISTS')
    out.mkdir(exist_ok=False)
    (out/'ADC6').mkdir()
    row = read(kit/'registry.json')['cases']['ADC6']
    d = read(kit/'proof/ADC6/routes.json')
    spec = dict(bindings=row['bindings'], projectHash=row['projectHash'], board=d['board'],
                pastBills=[sha(p) for p in sorted(ret.glob('*/bom.xlsx'))],
                archivedProjectSHA=report['groups']['ADC6']['projectHash'])
    (out/'spec.json').write_text(json.dumps(spec,indent=2),encoding='utf-8')
    for p in ('00_Muse.txt','01_review.txt'):
        shutil.copyfile(here/p,out/p)
    shutil.copyfile(here/'01_review.txt',out/'ADC6/01_review.txt')
    for p in ('check_files.py','SOURCES.txt'):
        shutil.copyfile(kit/p,out/p)
    for f in (kit/'scripts').glob('*/*.py'):
        if f.name in ('collect.py','prepare.py'):
            continue
        dest = out/f.relative_to(kit)
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(f,dest)
    (out/'scripts/stage87r2').mkdir()
    shutil.copyfile(here/'finish.py',out/'scripts/stage87r2/finish.py')
    files = sorted(f for f in out.rglob('*') if f.is_file())
    manifest = out/'SHA256SUMS.txt'
    manifest.write_text(''.join(sha(f)+'  '+f.relative_to(out).as_posix()+'\n' for f in files),encoding='utf-8')
    with zipfile.ZipFile(archive,'x') as z:
        for f in [manifest]+files:
            z.writestr(zipfile.ZipInfo(f.relative_to(out).as_posix(),(2026,12,18,0,0,0)),f.read_bytes(),compress_type=8)
    with zipfile.ZipFile(archive) as z:
        check(z.testzip() is None,'CRC')
        print(archive, len(z.namelist()), archive.stat().st_size, sha(archive))


if __name__=='__main__':
    pack(*map(Path,sys.argv[1:]))
