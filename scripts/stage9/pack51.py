"""S51 portable package. Keep the original S48 test data, offline flags and evidence."""
from pathlib import Path
from hashlib import sha256
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
BASE = 'ea5296549838e316dee08309ebb113bde269dcff41a4828b17a8e3e84fcf334b'
RECORD = 'bbf4fbd8ce97bde7b19f87ce5f989ff40a20115d656bc6bcee2b3c8d359c7133'


def pack(src, record, fixtures, out):
    if sha256(src.read_bytes()).hexdigest()!=BASE or sha256(record.read_bytes()).hexdigest()!=RECORD:
        raise ValueError('S48 pinned inputs required')
    with zipfile.ZipFile(src) as z:
        files={k:z.read(k) for k in z.namelist() if k not in {'run.py','00_START.md','SHA256SUMS'}}
    for k in ('brain/choice51.py','brain/studio.py','scripts/stage9/accept51.py',
              'scripts/stage9/check51.py','web/index.html','web/studio.js','web/studio.css','web/NOTICE.txt'):
        files[k]=(ROOT/k).read_bytes()
    if b'choice51' not in files['web/studio.js']:
        raise ValueError('Build studio first')
    files['cases/S48_CP42_TVL_H_G.epro2_record.json']=record.read_bytes()
    for prefix in ('demo','short','wrong_day','missing','altered','tie'):
        name=prefix+'51.json'
        files['cases/'+name]=(fixtures/name).read_bytes()
    files['00_START.md']=(ROOT/'docs/S49_S50_S51.md').read_bytes()
    files['run.py']=(ROOT/'scripts/stage9/mini51.py').read_bytes()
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
