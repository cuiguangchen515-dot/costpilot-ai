"""Assemble a verification kit around the unmodified Windows candidate."""
from pathlib import Path
import sys
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import HERE, ROOT, NAME, write, sha, sums


def kit(out):
    raw=(out/NAME).read_bytes()
    files={NAME:raw,'candidate.sha256':(sha(raw)+'  '+NAME+'\n').encode(),
           '00_START.md':(HERE/'MUSE.md').read_bytes(),'verify81.py':(HERE/'verify81.py').read_bytes()}
    for test in ['check63','accept63','accept72','accept75','check69','check78']:
        key='scripts/stage9/'+test+'.py'
        files[key]=(ROOT/key).read_bytes()
    files['SHA256SUMS']=sums(files)
    write(out/'CostPilot_S81_Muse.zip',files)


def developer(out):
    with zipfile.ZipFile(out/NAME) as z:
        files={k[len('CostPilot/'):]:z.read(k) for k in z.namelist() if k!='CostPilot/SHA256SUMS'}
    # Keep product integrity data separate from the developer distribution.
    with zipfile.ZipFile(out/NAME) as z:
        files['product/rc1/installed-SHA256SUMS']=z.read('CostPilot/SHA256SUMS')
    for rel in ['product/rc1','frontend/src/studio']:
        for path in (ROOT/rel).iterdir():
            if path.is_file() and path.suffix in ('.py','.md','.cjs','.cmd','.txt','.tsx','.ts','.css','.json','.html'):
                files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    for k in ['frontend/package.json','frontend/package-lock.json','frontend/tsconfig.json','frontend/tsconfig.node.json',
              'frontend/build-studio.cjs','evidence99/close63.json','evidence99/close78.json','evidence99/review78.json',
              'evidence99/development81.json','docs/S78_CLOSEOUT.md','docs/V1_RELEASE.md','docs/S81_RC1.md']:
        files[k]=(ROOT/k).read_bytes()
    for test in ['check63','accept63','accept72','accept75','check69','check78','accept78','close78','review78']:
        key='scripts/stage9/'+test+'.py'
        files[key]=(ROOT/key).read_bytes()
    files['S81_delta.bundle']=(out/'S81_delta.bundle').read_bytes()
    files['00_START.md']=files['docs/S81_RC1.md']
    for k in ('Start.cmd','README.txt','start.py','VERSION.json'):
        files['product/rc1/'+k]=files.pop(k)
    files['SHA256SUMS']=sums(files)
    write(out/'CostPilot_S81_Development.zip',files)


def rebuild(out):
    manifest=(HERE/'installed-SHA256SUMS').read_bytes()
    if sha(manifest)!='e432de9ddd6c3a79ce8e4e39823b592544d5c22079af7447a6fa650260e68105':
        raise ValueError('Expected the original 93-file RC1 manifest')
    payload={}
    for line in manifest.decode().splitlines():
        pin,name=line.split('  ',1)
        if name in ('Start.cmd','README.txt','start.py','VERSION.json'):
            path=HERE/name
        elif name in ('brain/BANK30_ONLY','brain/OFFLINE_ONLY','samples/led.epro2',
                      'samples/led.json','samples/four.epro2') and (HERE/'inputs').is_dir():
            # A source checkout must not switch the development server to offline mode.
            # S81 developer archives store these five files at the archive root instead.
            path=HERE/'inputs'/name
        else:
            path=ROOT/name
        if name.startswith('web/') and not path.is_file():
            raise FileNotFoundError('Run node frontend/build-studio.cjs first')
        data=path.read_bytes()
        if name in ('Start.cmd','README.txt'):
            data=data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        if sha(data)!=pin:
            raise ValueError('Changed candidate file: '+name)
        payload['CostPilot/'+name]=data
    payload['CostPilot/SHA256SUMS']=manifest
    write(out/NAME,payload)


if __name__=='__main__':
    modes={'kit':kit,'developer':developer,'rebuild':rebuild}
    if not __debug__ or len(sys.argv)!=3 or sys.argv[1] not in modes:
        raise SystemExit('kit.py kit|developer|rebuild output-directory')
    modes[sys.argv[1]](Path(sys.argv[2]))
