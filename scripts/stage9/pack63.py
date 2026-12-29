"""S63 standalone test package, no previous customer return files."""
from pathlib import Path
import sys,zipfile,hashlib

ROOT=Path(__file__).resolve().parents[2]
PIN='ca8dd5d185da766fa453ed7e68bbdba2c43144ff7bad73283a4e5f5518775f66'


def pack(base,destination):
    if hashlib.sha256(base.read_bytes()).hexdigest()!=PIN:raise ValueError('Use original S60 R1 distribution')
    with zipfile.ZipFile(base) as z:
        files={k:z.read(k) for k in z.namelist() if (k.startswith(('brain/','refs99/','scripts/')) and
            not k.startswith('scripts/stage9/')) or k=='LICENSE'}
    for k in ('brain/mcu63.py','brain/templates/CP73_MCU_NATIVE.epro2','brain/active60.py','brain/templates/CP73_AMP_NATIVE.epro2','brain/flow33.py','brain/studio.py',
              'scripts/stage9/accept63.py','scripts/stage9/check63.py',
              'web/index.html','web/studio.js','web/studio.css','web/NOTICE.txt'):
        files[k]=(ROOT/k).read_bytes()
    if b'mcu63' not in files['web/studio.js']:raise ValueError('Build studio first')
    files['00_START.md']=(ROOT/'docs/S61_S62_S63.md').read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini63.py').read_bytes()
    files['SHA256SUMS']=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(files.items())).encode()
    with zipfile.ZipFile(destination,'x',8,compresslevel=9) as z:
        for k,v in sorted(files.items()):z.writestr(k,v)
    with zipfile.ZipFile(destination) as z:
        if z.testzip() or destination.stat().st_size>=1000000:raise ValueError('Check package')
    print(len(files)-1,destination.stat().st_size,hashlib.sha256(destination.read_bytes()).hexdigest())


if __name__=='__main__':pack(*map(Path,sys.argv[1:]))
