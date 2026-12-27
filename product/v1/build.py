"""Package only runtime files, using a previously verified S57 distribution."""
from hashlib import sha256
from pathlib import Path
import sys
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
S57='7626b6d889684a33de3b866f24baf30b5b81e92422f1538fd04ba09703985e2d'


def build(base,destination):
    if sha256(base.read_bytes()).hexdigest()!=S57:
        raise ValueError('Expected original S57 Muse archive')
    with zipfile.ZipFile(base) as z:
        files={k:z.read(k) for k in z.namelist() if (k.startswith(('brain/','refs99/','scripts/')) and not k.startswith('scripts/stage9/')) or k=='LICENSE'}
    for name in ['brain/flow33.py','brain/studio.py','web/studio.js','web/studio.css','web/NOTICE.txt','web/index.html']:
        files[name]=(ROOT/name).read_bytes()
    if b'1.0' not in files['web/studio.js'] or b'sample:"FFL"' not in files['web/studio.js']:
        raise ValueError('Build preview frontend first')
    for name in ['Start.cmd','start.py','README.txt']:
        files[name]=(HERE/name).read_bytes()
    files['SHA256SUMS']=''.join(sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(files.items())).encode()
    with zipfile.ZipFile(destination,'x',8,compresslevel=9) as z:
        for name,content in sorted(files.items()):
            z.writestr('CostPilot/'+name,content)
    with zipfile.ZipFile(destination) as z:
        assert not z.testzip()
    print(len(files)-1,destination.stat().st_size,sha256(destination.read_bytes()).hexdigest())


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
