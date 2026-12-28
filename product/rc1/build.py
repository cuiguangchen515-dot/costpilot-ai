"""Create a portable candidate from the verified S78 kit and built studio assets."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = '3a0692fe1a21b07366e78f808a1aa156484a92f85548701a5ab2febb5be23dc0'
NAME = 'CostPilot_AI_v1.0_RC1_Windows.zip'


def sha(v):
    return hashlib.sha256(v).hexdigest()


def write(path, files):
    with zipfile.ZipFile(path, 'x') as z:
        for k,v in sorted(files.items()):
            info = zipfile.ZipInfo(k,(2026,12,29,0,0,0))
            z.writestr(info,v,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(path) as z:
        assert not z.testzip() and all(z.read(k)==v for k,v in files.items())
    assert path.stat().st_size<1000000
    print(path.name,len(files),path.stat().st_size,sha(path.read_bytes()))


def sums(files):
    return ''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items())).encode()


def build(source,out):
    assert sha(source.read_bytes())==PIN
    with zipfile.ZipFile(source) as z:
        files={k:z.read(k) for k in z.namelist() if k.startswith(('brain/','web/','refs99/','samples/'))
               or (k.startswith('scripts/') and not k.startswith('scripts/stage9/')) or k=='LICENSE'}
    for k in ('brain/studio.py','web/index.html','web/studio.js','web/studio.css'):
        files[k]=(ROOT/k).read_bytes()
    for k in ('Start.cmd','README.txt','start.py'):
        data=(HERE/k).read_text(encoding='utf8')
        files[k]=data.replace('\n','\r\n').encode() if k!='start.py' else data.encode()
    assert b'V1.0 RC1' in files['web/studio.js'] and b'guide81' in files['web/studio.css']
    assert b'1.0.0-rc.1' in files['brain/studio.py']
    assert {'brain/BANK30_ONLY','brain/OFFLINE_ONLY','web/NOTICE.txt'}<=files.keys()
    meta=dict(product='CostPilot AI',version='1.0.0-rc.1',date='2026-12-29',platform='Windows',
              python='>=3.11',files=len(files)+1,live=False,release=False,boardQuote='INCOMPLETE',
              source='S78 R1',sourceSHA256=PIN,nativeDRC='NOT_RUN',verifiedSavings=None)
    files['VERSION.json']=(json.dumps(meta,indent=2)+'\n').encode()
    files['SHA256SUMS']=sums(files)
    write(out/NAME, {'CostPilot/'+k:v for k,v in files.items()})


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('build.py CostPilot_S78_Muse_R1.zip new-output-directory')
    build(Path(sys.argv[1]),Path(sys.argv[2]))
