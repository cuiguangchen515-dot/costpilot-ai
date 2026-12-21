"""Build the S9.7 test kit from a clean source checkout with frontend dependencies installed."""
from pathlib import Path
import hashlib,subprocess,sys,zipfile

ROOT=Path(__file__).resolve().parents[2]

def make(dest):
    subprocess.run(['node','frontend/build-studio.cjs'],check=True,cwd=ROOT)
    paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split(chr(0))
    if subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT):
        raise SystemExit('Commit or stash tracked changes before packaging.')
    files={}
    for n in paths:
        if n.startswith(('brain/','scripts/stage4/','scripts/stage56/','scripts/stage7/','scripts/stage8','scripts/stage9/','frontend/src/stage84/')) or n in ('LICENSE','docs/third-party.md'):
            if n.endswith(('.py','.json','.epro2','.cjs','.ts','.md')) or n=='LICENSE':
                files[n]=(ROOT/n).read_bytes()
    for n in ['index.html','studio.js','studio.css','NOTICE.txt']:
        files['web/'+n]=(ROOT/'web'/n).read_bytes()
    files['run.py']=files.pop('scripts/stage9/kit.py')
    files['00_Muse.md']=files.pop('scripts/stage9/muse.md')
    files['COMMIT.txt']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT)
    files['SHA256SUMS.txt']=''.join(hashlib.sha256(b).hexdigest()+'  '+k+'\n' for k,b in sorted(files.items())).encode()
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for k,b in sorted(files.items()):z.writestr('Muse_S97/'+k,b)
    print(len(files)-1,'checked files')

if __name__=='__main__':make(Path(sys.argv[1]))
