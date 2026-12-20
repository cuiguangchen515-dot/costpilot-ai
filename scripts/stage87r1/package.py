"""Build the read-only S8.7 R1 kit from the exact earlier kit and recorded return."""
import shutil
from cam87 import review, CASES, sha, read, check, Path, sys, json, zipfile


def pack(prev, ret, out, zfile):
    here = Path(__file__).resolve().parent
    evidence = review(prev, ret)
    out.mkdir(exist_ok=False)
    catalog = {}
    for n, c in read(prev/'registry.json')['cases'].items():
        folder = out / 'proof' / n
        folder.mkdir(parents=True)
        shutil.copyfile(prev/'proof'/n/'routes.json', folder/'routes.json')
        row = {k: c[k] for k in ('bindings', 'routesSHA', 'sha256')}
        row.update(expectedTitle='CP87_'+n+'_S87_1218', projectHash=evidence[n]['projectHash'])
        catalog[n] = row
    check(set(catalog) == set(CASES), 'CASES')
    (out/'registry.json').write_text(json.dumps(dict(cases=catalog), indent=2), encoding='utf-8')
    for name in ('00_Muse.txt', '01_review.txt'):
        shutil.copyfile(here/name, out/name)
    for name in ('check_files.py', 'SOURCES.txt'):
        shutil.copyfile(prev/name, out/name)
    for src in (prev/'scripts').glob('*/*.py'):
        if src.name in ('batch87.py', 'collect.py'):
            continue
        dest = out / src.relative_to(prev)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    scripts = out / 'scripts' / 'stage87r1'
    scripts.mkdir()
    for name in ('prepare.py', 'current.py', 'collect.py'):
        shutil.copyfile(here/name, scripts/name)
    files = sorted(p for p in out.rglob('*') if p.is_file())
    manifest = out / 'SHA256SUMS.txt'
    manifest.write_text(''.join(sha(p)+'  '+p.relative_to(out).as_posix()+'\n' for p in files), encoding='utf-8')
    with zipfile.ZipFile(zfile, 'x') as z:
        for p in [manifest]+files:
            z.writestr(zipfile.ZipInfo(p.relative_to(out).as_posix(), (2026,12,18,0,0,0)), p.read_bytes(), compress_type=8)
    with zipfile.ZipFile(zfile) as z:
        check(z.testzip() is None, 'CRC')


if __name__ == '__main__':
    pack(*map(Path, sys.argv[1:]))
