"""Build an offline pure Python preview wheel from the verified portable runtime."""
from pathlib import Path
import base64,csv,hashlib,io,json,sys,zipfile
PACKAGE='costpilot_ai'
VERSION='1.6.0.dev404'
RUNTIME='1.6.0-preview.4+review.4'
def sha(b):return hashlib.sha256(b).hexdigest()
def ensure(ok):
    if not ok:raise ValueError('Unexpected runtime contents or version')
def build(root,out):
    raw=(root/'SHA256SUMS').read_bytes()
    files={}
    for line in raw.decode().splitlines():
        digest,member=line.split('  ',1)
        p=root/member
        ensure(not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and
               p.resolve().relative_to(root.resolve()).as_posix()==member and member not in files)
        files[member]=p.read_bytes()
        ensure(sha(files[member])==digest)
    ensure(set(files)=={p.relative_to(root).as_posix() for p in root.rglob('*')
            if p.is_file() and '__pycache__' not in p.parts}-{'SHA256SUMS'})
    info=json.loads(files['VERSION.json'])
    ensure(info['release'] is False and info['version']==RUNTIME)
    files['SHA256SUMS']=raw
    dist=PACKAGE+'-'+VERSION+'.dist-info/'
    data={PACKAGE+'/app/'+k:b for k,b in files.items()}
    data[PACKAGE+'/__init__.py']=b''
    data[PACKAGE+'/__main__.py']=("""from pathlib import Path
import hashlib,os,sys
def main():
    root=Path(__file__).resolve().parent/'app'
    if hashlib.sha256((root/'SHA256SUMS').read_bytes()).hexdigest()!='PIN':
        raise SystemExit('CostPilot manifest mismatch')
    import subprocess
    return subprocess.call([sys.executable,'-I','-S','-B','-X','utf8',str(root/'start.py'),*sys.argv[1:]])
if __name__=='__main__':sys.exit(main())
""").replace('PIN',sha(raw)).encode()
    data[dist+'WHEEL']=b'Wheel-Version: 1.0\nGenerator: costpilot-preview\nRoot-Is-Purelib: true\nTag: py3-none-any\n'
    data[dist+'METADATA']=('Metadata-Version: 2.1\nName: costpilot-ai\nVersion: '+VERSION+
       '\nSummary: Offline CostPilot board review workbench (development preview)\nRequires-Python: >=3.11\nLicense: MIT\nDescription-Content-Type: text/markdown\n\n'+
       'Local review only. Run `costpilot --check` then `costpilot`. Module simulation requires ngspice. No purchase or fabrication approval.\n').encode()
    data[dist+'entry_points.txt']=b'[console_scripts]\ncostpilot = costpilot_ai.__main__:main\n'
    for k in ('LICENSE','PDF-LICENSE.txt'):data[dist+k]=files[k]
    record=io.StringIO(newline='')
    writer=csv.writer(record)
    for k,b in sorted(data.items()):
        digest=base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip('=')
        writer.writerow([k,'sha256='+digest,len(b)])
    writer.writerow([dist+'RECORD','',''])
    data[dist+'RECORD']=record.getvalue().encode()
    out.mkdir(exist_ok=True,parents=True)
    wheel=out/(PACKAGE+'-'+VERSION+'-py3-none-any.whl')
    with zipfile.ZipFile(wheel,'x') as z:
        for k,b in sorted(data.items()):
            z.writestr(zipfile.ZipInfo(k,(2026,12,31,0,0,0)),b,zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(wheel) as z:ensure(z.testzip() is None and all(z.read(k)==b for k,b in data.items()))
    print(wheel,sha(wheel.read_bytes()),flush=True)
    return wheel
if __name__=='__main__':
    if len(sys.argv)!=3: raise SystemExit('make_wheel.py CostPilot OUTPUT_DIR')
    build(Path(sys.argv[1]),Path(sys.argv[2]))
