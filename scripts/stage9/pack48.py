"""Rebuild the S48 offline review package from the pinned S45 inventory."""
import hashlib
import sys
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[2]
PIN="8b29633c17bf39d66a8c9eb4bf28c674453ec9a41f9f51ae776ee3dc6134c448"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pack(src,out,review,tests):
    if sha(src.read_bytes())!=PIN:raise ValueError("S45 baseline")
    files={}
    with zipfile.ZipFile(src) as z:
        for n in z.namelist():
            if n in ("brain/BANK30_ONLY","brain/OFFLINE_ONLY"):
                files[n]=z.read(n)
            elif n.startswith(("brain/","scripts/","refs99/","web/")) or n=="LICENSE":
                files[n]=(ROOT/n).read_bytes()
    for n in ("brain/board48.py","scripts/stage9/accept48.py","scripts/stage9/check48.py"):
        files[n]=(ROOT/n).read_bytes()
    for n,expected in {
        'CP42_TVL_H_G.epro2':'0939284b57593533b9dc6dc876644ee8aff163ad59d9315fbad6276e2dd1cf55',
        'S45_CP42_TVL_H_G.epro2_budget.json':'5f44a5b3974f2447be9f8de816e87a8768570a7b50ba0bb0c846d2b054860138',
    }.items():
        data=(review/n).read_bytes()
        if sha(data)!=expected:raise ValueError(n)
        files['cases/'+n]=data
    for name in ('demo','fee_missing','short','wrong_day','altered_record'):
        n=name+'.json'
        files['cases/'+n]=(tests/n).read_bytes()
    if b"board48" not in files["web/studio.js"]:raise ValueError("Build studio first")
    files["00_START.md"]=(ROOT/"docs/S46_S47_S48.md").read_bytes()
    files["run.py"]=(ROOT/"scripts/stage9/mini48.py").read_bytes()
    files["SHA256SUMS"]="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items())).encode()
    with zipfile.ZipFile(out,"x",8,compresslevel=9) as z:
        for n,v in sorted(files.items()):z.writestr(n,v)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or out.stat().st_size>=1000000:raise ValueError("Package check")
    print(len(files),out.stat().st_size,sha(out.read_bytes()))


if __name__=="__main__":pack(*map(Path,sys.argv[1:]))
