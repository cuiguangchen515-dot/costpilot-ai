"""Check original S8.12 downloads against the issued kit, using an isolated output."""
import hashlib,subprocess,sys,tempfile,zipfile
from pathlib import Path
kit,ret=map(Path,sys.argv[1:])
def check(ok,msg):
    if not ok:raise ValueError(msg)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
check(digest(kit)=='a32e3b4af235bd22cd5ff8d80544fd40ea0e3bd7ad471094c353c5b1fa9e6f13','KIT')
with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(ret) as z,zipfile.ZipFile(kit) as k:
    base=Path(tmp)
    k.extractall(base)
    subprocess.run([sys.executable,'-B',str(base/'check_files.py')],check=True)
    names={'01_review.txt','prefix.json','pad.json','fields.json','channel.json','check.json'}
    check(len(z.namelist())==6 and set(z.namelist())==names and
          sum(i.file_size for i in z.infolist())<1000000 and z.testzip() is None,'CONTENTS')
    folder=base/'return812'
    folder.mkdir()
    for n in names-{'check.json'}:
        (folder/n).write_bytes(z.read(n))
    subprocess.run([sys.executable,'-B',str(base/'collect812.py')],check=True,stdout=subprocess.PIPE)
    with zipfile.ZipFile(base/'Muse_return_S812.zip') as new:
        for name in sorted(names):check(new.read(name)==z.read(name),'REPLAY '+name)
print('6/6 replayed member bytes match. UI reviewed separately.',digest(ret))
