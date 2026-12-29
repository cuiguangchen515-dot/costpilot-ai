"""Create the offline RC1 test kit from tracked files and the compiled UI."""
from pathlib import Path
import hashlib,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[2]


def build(dest,stage='RC1',extra=None):
    if dest.exists():raise FileExistsError(dest)
    raw=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT)
    files={}
    for name in raw.decode().split(chr(0)):
        if not name: continue
        if name.startswith(('scripts/stage4/','scripts/stage56/','scripts/stage7/','scripts/stage8',
                            'scripts/stage9/','frontend/src/stage84/','refs99/','brain/')):
            if not name.endswith(('.py','.json','.epro2','.cjs','.js','.ts','.md')):continue
        elif name not in ('LICENSE','docs/third-party.md',f'docs/S99_{stage}.md','desktop_r42.py'):
            continue
        files[name]=(ROOT/name).read_bytes()
    files['run.py']=files.pop('scripts/stage9/kit.py')
    files['00_START.md']=files.pop(f'docs/S99_{stage}.md')
    for asset in ('studio.css','studio.js','NOTICE.txt','index.html'):
        files['web/'+asset]=(ROOT/'web'/asset).read_bytes()
    for name,path in (extra or {}).items():
        if name in files or '..' in Path(name).parts or Path(name).is_absolute():
            raise ValueError(name)
        files[name]=path.read_bytes()
    files['SHA256SUMS.txt']=''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n'
                                     for n,b in sorted(files.items())).encode()
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):z.writestr(f'CostPilot_{stage}/'+name,data)
    print(stage+'_KIT',len(files),'files',hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__=='__main__':build(Path(sys.argv[1]))