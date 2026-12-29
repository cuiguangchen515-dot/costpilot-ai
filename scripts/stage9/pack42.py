"""Rebuild the S42 offline review package from the pinned S39.1 inventory."""
import hashlib
import sys
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[2]
PIN="f91d45ec2cee654284380535bad348d17c66d65c4c9e0f7945dd4c139a635342"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pack(src,out,cases):
    if sha(src.read_bytes())!=PIN:raise ValueError("S39.1 baseline")
    files={}
    with zipfile.ZipFile(src) as z:
        for n in z.namelist():
            if n in ("brain/BANK30_ONLY","brain/OFFLINE_ONLY"):
                files[n]=z.read(n)
            elif n.startswith(("brain/","scripts/","refs99/","web/")) or n=="LICENSE":
                files[n]=(ROOT/n).read_bytes()
    for n in ("brain/header40.py","scripts/stage9/accept42.py","scripts/stage9/check42.py"):
        files[n]=(ROOT/n).read_bytes()
    for n in ("DEMO.json","MISSING.json","SHORT.json"):
        files["cases/"+n]=(cases/n).read_bytes()
    if b"header42" not in files["web/studio.js"]:raise ValueError("Build studio first")
    files["00_START.md"]=(ROOT/"docs/S40_S41_S42.md").read_bytes()
    files["run.py"]=(ROOT/"scripts/stage9/mini42.py").read_bytes()
    files["SHA256SUMS"]="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items())).encode()
    with zipfile.ZipFile(out,"x",8,compresslevel=9) as z:
        for n,v in sorted(files.items()):z.writestr(n,v)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or out.stat().st_size>=1000000:raise ValueError("Package check")
    print(len(files),out.stat().st_size,sha(out.read_bytes()))


if __name__=="__main__":pack(*map(Path,sys.argv[1:]))
