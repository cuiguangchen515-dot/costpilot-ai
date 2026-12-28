"""Create small CP66 offline deliverables from the pinned CP63 distribution."""
import hashlib,sys,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PIN='1a789fa55effa642d7fad2fa498e62379757e728224e2bdcac5a51f132508ef2'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(files,path,limit):
    files={**files,'SHA256SUMS':''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items())).encode()}
    with zipfile.ZipFile(path,'x',8,compresslevel=9) as z:
        for k,v in sorted(files.items()):
            entry=zipfile.ZipInfo(k,(2026,12,28,0,0,0))
            z.writestr(entry,v,compress_type=8,compresslevel=9)
    with zipfile.ZipFile(path) as z:
        assert not z.testzip() and len(z.namelist())==len(files)
    assert path.stat().st_size<limit
    print(path.name,len(files),path.stat().st_size,sha(path.read_bytes()))


def package(previous,target):
    if sha(previous.read_bytes())!=PIN:raise ValueError('Use the original CP63 Muse build')
    with zipfile.ZipFile(previous) as z:
        files={k:z.read(k) for k in z.namelist() if k not in ('SHA256SUMS','run.py','00_START.md')}
    names=['brain/active60.py','brain/mcu63.py','brain/studio.py','brain/layout66.py','brain/stack66.json',
           'scripts/stage9/accept66.py','scripts/stage9/check66.py',
           'web/index.html','web/studio.css','web/studio.js','web/NOTICE.txt']
    for k in names:files[k]=(ROOT/k).read_bytes()
    assert b'layout66' in files['web/studio.js'] and b'rt66-stats' in files['web/studio.css']
    files['00_START.md']=(ROOT/'docs/S64_S65_S66.md').read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini66.py').read_bytes()
    write(files,target,1000000)


if __name__=='__main__':
    if not __debug__:raise SystemExit('Use Python without -O')
    package(*map(Path,sys.argv[1:]))
