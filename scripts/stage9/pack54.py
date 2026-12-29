"""Build a small offline test bundle with the real S51 CP42 board return."""
from hashlib import sha256
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
BASE='c52cc3ad9ce584d80bb57a11548c5b3bae5385de68bf45feaa16737882da9659'
SOURCE='5b3a62d70f61739bb805ab14bc1e3f132887e29a6cec3aa8410bb1a9566b65e0'


def pack(src, board, fixtures, out):
    if sha256(src.read_bytes()).hexdigest()!=BASE or sha256(board.read_bytes()).hexdigest()!=SOURCE:
        raise ValueError('Original S51 inputs required')
    with zipfile.ZipFile(src) as z:
        files={k:z.read(k) for k in z.namelist() if k not in {'run.py','00_START.md','SHA256SUMS'}}
    for k in ('brain/native54.py','brain/studio.py','brain/evidence34.py','brain/receipts34.json',
              'scripts/stage9/accept54.py','scripts/stage9/check54.py',
              'web/index.html','web/studio.js','web/studio.css','web/NOTICE.txt'):
        files[k]=(ROOT/k).read_bytes()
    if b'native54' not in files['web/studio.js']:
        raise ValueError('Build studio first')
    files['cases/S51_D_after.epro2']=board.read_bytes()
    for name in ('drift54.epro2','altered54.json'):
        files['cases/'+name]=(fixtures/name).read_bytes()
    files['00_START.md']=(ROOT/'docs/S52_S53_S54.md').read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini54.py').read_bytes()
    files['SHA256SUMS']=''.join(sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(files.items())).encode()
    with zipfile.ZipFile(out,'x',8,compresslevel=9) as z:
        for k,v in sorted(files.items()):
            z.writestr(k,v)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or out.stat().st_size>=1000000:
            raise ValueError('Package check')
    print(len(files)-1,out.stat().st_size,sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    pack(*map(Path,sys.argv[1:]))
