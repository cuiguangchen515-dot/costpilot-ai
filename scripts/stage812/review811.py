"""Check original S8.11 downloads against the issued kit, using an isolated output."""
import hashlib,subprocess,sys,tempfile,zipfile
from pathlib import Path
kit,ret=map(Path,sys.argv[1:])
def check(ok,msg):
    if not ok:raise ValueError(msg)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
check(digest(kit)=='3b85f3995d2cb8e319d9d850ea55600cc32eebef4b21a1204ab44ec42f7497af','KIT')
with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(ret) as z,zipfile.ZipFile(kit) as k:
    base=Path(tmp)
    k.extractall(base)
    subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
    names={'01_review.txt','spans.json','match.json','width.json','check.json'}
    check(len(z.namelist())==5 and set(z.namelist())==names and
          sum(i.file_size for i in z.infolist())<1000000 and z.testzip() is None,'CONTENTS')
    folder=base/'return811'
    folder.mkdir()
    for n in names-{'check.json'}:
        (folder/n).write_bytes(z.read(n))
    subprocess.run([sys.executable,'-B',str(base/'collect811.py')],check=True,stdout=subprocess.PIPE)
    with zipfile.ZipFile(base/'Muse_return_S811.zip') as new:
        for name in sorted(names):check(new.read(name)==z.read(name),'REPLAY '+name)
print('5/5 replayed member bytes match. UI reviewed separately.',digest(ret))
