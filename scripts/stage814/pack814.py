import sys,json,hashlib,shutil,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent

def archive(d,path):
    files=sorted(p for p in d.rglob('*') if p.is_file() and p!=d/'SHA256SUMS.txt')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    sums=d/'SHA256SUMS.txt'
    sums.write_bytes(''.join(sha(p)+'  '+p.relative_to(d).as_posix()+'\n' for p in files).encode())
    with zipfile.ZipFile(path,'x') as z:
        for p in [sums]+files:
            z.writestr(zipfile.ZipInfo(p.relative_to(d).as_posix(),(2026,12,20,0,0,0)),p.read_bytes(),compress_type=8)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError('CRC')
    print(path.name,path.stat().st_size,sha(path))

def package(old,qa,out):
    out.mkdir()
    for k in ('proof','scripts'):
        shutil.copytree(old/k,out/k)
    for k in ('check_files.py','SOURCES.txt'):
        shutil.copyfile(old/k,out/k)
    ids=set(json.loads((old/'old.json').read_bytes()))
    ids.add(json.loads((HERE.parent/'stage813r1b/lock.json').read_bytes())['projectHash'])
    (out/'old.json').write_bytes(json.dumps(sorted(ids),indent=2).encode())
    for k in ('stage813r1a/diagnosis.py','stage813r1b/continuation.py','stage814/direct814.py'):
        (out/'scripts'/k).parent.mkdir(exist_ok=True)
        shutil.copyfile(HERE.parent/k,out/'scripts'/k)
    for k in ('00_Muse.txt','01_review.txt','rounds.txt','run.py'):
        shutil.copyfile(HERE/k,out/k)
    (out/'projects').mkdir()
    cases=json.loads((qa/'results.json').read_bytes())['cases']['LDO']
    for k in 'UVN':
        name=cases[k]['file']
        if hashlib.sha256((qa/name).read_bytes()).hexdigest()!=cases[k]['sha256']:
            raise ValueError('HASH')
        shutil.copyfile(qa/name,out/'projects'/name)
    (out/'trials.json').write_bytes(json.dumps(cases,indent=2).encode())
    archive(out,out.parent/'Muse_S814.zip')

if __name__=='__main__':
    package(*map(Path,sys.argv[1:]))
