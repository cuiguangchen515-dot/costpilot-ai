"""S60 standalone test package, no previous customer return files."""
from pathlib import Path
import sys,zipfile,hashlib

ROOT=Path(__file__).resolve().parents[2]
PIN='7626b6d889684a33de3b866f24baf30b5b81e92422f1538fd04ba09703985e2d'


def pack(base,destination):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=PIN:raise ValueError('Use original S57 distribution')
    with zipfile.ZipFile(base) as z:
        files={k:z.read(k) for k in z.namelist() if (k.startswith(('brain/','refs99/','scripts/')) and
            not k.startswith('scripts/stage9/')) or k=='LICENSE'}
    for k in ('brain/active60.py','brain/templates/CP73_AMP_NATIVE.epro2','brain/flow33.py','brain/studio.py',
              'scripts/stage9/accept60.py','scripts/stage9/check60.py',
              'web/index.html','web/studio.js','web/studio.css','web/NOTICE.txt'):
        files[k]=(ROOT/k).read_bytes()
    if b'active60' not in files['web/studio.js']:raise ValueError('Build studio first')
    files['00_START.md']=(ROOT/'docs/S58_S59_S60.md').read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini60.py').read_bytes()
    files['SHA256SUMS']=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(files.items())).encode()
    with zipfile.ZipFile(destination,'x',8,compresslevel=9) as z:
        for k,v in sorted(files.items()):z.writestr(k,v)
    with zipfile.ZipFile(destination) as z:
        if z.testzip() or destination.stat().st_size>=1000000:raise ValueError('Check package')
    print(len(files)-1,destination.stat().st_size,hashlib.sha256(destination.read_bytes()).hexdigest())


if __name__=='__main__':pack(*map(Path,sys.argv[1:]))
