"""Build the offline S57 handoff from the pinned S54 distribution."""
from pathlib import Path
import sys
import zipfile
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[2]
BASE='88e5ec513ace8c232b49028103a664204c44316b64a346dd944bf61581a533e7'
SOURCE='ff4544d57bd398931e6f55b41b1a3fc5dad1f9ef9977b2ee5728319d0fe7f0dd'


def pack(src,board,negative,out):
    if sha256(src.read_bytes()).hexdigest()!=BASE or sha256(board.read_bytes()).hexdigest()!=SOURCE:
        raise ValueError('Original S54 inputs required')
    with zipfile.ZipFile(src) as z:
        files={k:z.read(k) for k in z.namelist() if k not in {'run.py','00_START.md','SHA256SUMS'}}
    for k in ('brain/native54.py','brain/native57.py','brain/studio.py',
              'scripts/stage9/accept57.py','scripts/stage9/check57.py',
              'web/index.html','web/studio.js','web/studio.css','web/NOTICE.txt'):
        files[k]=(ROOT/k).read_bytes()
    if b'native57' not in files['web/studio.js']:
        raise ValueError('Build studio first')
    files['cases/S54_E_after.epro2']=board.read_bytes()
    files['cases/altered57.json']=negative.read_bytes()
    files['00_START.md']=(ROOT/'docs/S55_S56_S57.md').read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini57.py').read_bytes()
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
