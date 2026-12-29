"""Rebuild the S45 offline review package from the pinned S42 inventory."""
import hashlib
import sys
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[2]
PIN="9fe5bd010fe6d176b1dbf26b61040e71f105efdbefdec4d85713f184aa30779e"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pack(src,out):
    if sha(src.read_bytes())!=PIN:raise ValueError("S42 baseline")
    files={}
    with zipfile.ZipFile(src) as z:
        for n in z.namelist():
            if n in ("brain/BANK30_ONLY","brain/OFFLINE_ONLY") or n.startswith("cases/"):
                files[n]=z.read(n)
            elif n.startswith(("brain/","scripts/","refs99/","web/")) or n=="LICENSE":
                files[n]=(ROOT/n).read_bytes()
    for n in ("brain/budget45.py","scripts/stage9/accept45.py","scripts/stage9/check45.py"):
        files[n]=(ROOT/n).read_bytes()
    if b"budget45" not in files["web/studio.js"]:raise ValueError("Build studio first")
    files["00_START.md"]=(ROOT/"docs/S43_S44_S45.md").read_bytes()
    files["run.py"]=(ROOT/"scripts/stage9/mini45.py").read_bytes()
    files["SHA256SUMS"]="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items())).encode()
    with zipfile.ZipFile(out,"x",8,compresslevel=9) as z:
        for n,v in sorted(files.items()):z.writestr(n,v)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or out.stat().st_size>=1000000:raise ValueError("Package check")
    print(len(files),out.stat().st_size,sha(out.read_bytes()))


if __name__=="__main__":pack(*map(Path,sys.argv[1:]))
