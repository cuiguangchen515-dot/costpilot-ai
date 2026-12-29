"""Build the separate no-dependency desktop pilot."""
import subprocess,sys,hashlib,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'brain'))
from desktop_cases import build

def make(dest):
    if subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT):
        raise SystemExit('Dirty checkout')
    assets={n:(ROOT/'brain'/n).read_bytes() for n in ('desktop98.py','folder98.py')}
    for a,b in [('start.py','start.py'),('desktop.md','00_README.md'),('Start.cmd','Start.cmd')]:
        assets[b]=(HERE/a).read_bytes()
    assets['Start.cmd']=assets['Start.cmd'].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    assets['COMMIT.txt']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT)
    with TemporaryDirectory() as tmp:
        assets['CP98_RC.epro2']=build('RC',Path(tmp)).read_bytes()
    assets['SHA256SUMS.txt']=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in sorted(assets.items())).encode()
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
        for n,data in sorted(assets.items()):z.writestr('Desktop_S98/'+n,data)

if __name__=='__main__':make(Path(sys.argv[1]))
