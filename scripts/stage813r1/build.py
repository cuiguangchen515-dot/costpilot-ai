"""Repackage one KiCad project. Keep all non-title data identical to the BOTH control."""
import hashlib
import json
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
NAME = 'CP813R1_LDO_401c4c4c'
OLD = 'CP813_BOTH_401c4c4c'
SOURCE_SHA = '05622df34080ff49d3024d40ac35fab2a4b9ff074b0afdc851aa537f639da030'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def project(folder):
    return folder/'projects'/(NAME+'.zip')

def rewrite(source,out):
    if sha(source)!=SOURCE_SHA:
        raise ValueError('CHANGED_BOTH')
    with ZipFile(source) as z:
        blobs={k:z.read(k) for k in z.namelist()}
    out.parent.mkdir(parents=True)
    with ZipFile(out,'x') as z:
        for k,v in sorted(blobs.items()):
            z.writestr(ZipInfo(k.replace(OLD,NAME),(2026,12,19,0,0,0)),
                       v.replace(OLD.encode(),NAME.encode()),compress_type=ZIP_DEFLATED)
    with ZipFile(out) as z:
        reverse={k.replace(NAME,OLD):z.read(k).replace(NAME.encode(),OLD.encode()) for k in z.namelist()}
        if len(blobs)!=10 or reverse!=blobs or z.testzip():
            raise ValueError('OUTSIDE_RENAME')

def build(old,prior,native,out):
    if out.exists():
        raise ValueError('FRESH_OUTPUT_REQUIRED')
    rewrite(old/'projects'/(OLD+'.zip'),project(out))
    for f in ('SOURCES.txt','check_files.py'):
        shutil.copyfile(old/f,out/f)
    shutil.copytree(old/'proof',out/'proof')
    ids=set(json.loads((old/'old.json').read_bytes()))
    for d in (prior,native):
        for file in d.glob('*/schematic.enet'):
            value=json.loads(file.read_bytes())['projectId']
            ids.add(hashlib.sha256(value.encode()).hexdigest())
    (out/'old.json').write_text(json.dumps(sorted(ids),indent=2))
    for f in ('00_Muse.txt','01_review.txt','run.py'):
        shutil.copyfile(HERE/f,out/f)
    for f in (old/'scripts').glob('*/*.py'):
        if f.parent.name=='stage813':continue
        q=out/f.relative_to(old)
        q.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(HERE.parent/f.parent.name/f.name,q)
    for f in ('stage813r1/channel.py','stage86/native86.py'):
        q=out/'scripts'/f
        q.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(HERE.parent/f,q)
    print(NAME,sha(project(out)),'10/10 restored',len(ids),'historical IDs excluded')

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
