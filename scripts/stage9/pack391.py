"""Use S33's verified portable file list. Package current code and newly built assets."""
from pathlib import Path
import sys
import hashlib
import zipfile
ROOT=Path(__file__).resolve().parents[2]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pack(src,out,cases):
    if sha(src.read_bytes())!="4216db1cdc34d3bd831185a6e4c6a8a42b7195cc9f8938be21d20b0ae3f0e6ac":
        raise ValueError("Wrong baseline")
    files={}
    with zipfile.ZipFile(src) as z:
        for key in z.namelist():
            if key.startswith("cases/") or key in ("brain/BANK30_ONLY","brain/OFFLINE_ONLY"):
                files[key]=z.read(key)
            elif key.startswith(("brain/","scripts/","refs99/","web/")) or key=="LICENSE":
                files[key]=(ROOT/key).read_bytes()
    for key in ["brain/connector35.py","brain/evidence34.py","brain/receipts34.json","brain/review36.py",
                "scripts/stage9/accept36.py","brain/catalog37.py","brain/supply38.py","brain/optimize39.py",
                "scripts/stage9/accept39.py","brain/origin39.py","scripts/stage9/accept391.py","scripts/stage9/check391.py"]:
        files[key]=(ROOT/key).read_bytes()
    for name in ("CP39_FVL_H_G.epro2",):
        files["cases/"+name]=(cases/name).read_bytes()
    if b"source39" not in files["web/studio.js"]:
        raise ValueError("Please build studio")
    files["00_START.md"]=(ROOT/"docs/S39_BRAND.md").read_bytes()
    files["run.py"]=(ROOT/"scripts/stage9/mini391.py").read_bytes()
    files["SHA256SUMS"]="".join(sha(v)+"  "+k+"\n" for k,v in sorted(files.items())).encode()
    with zipfile.ZipFile(out,"x",8,compresslevel=9) as z:
        for k,v in sorted(files.items()):
            z.writestr(k,v)
    with zipfile.ZipFile(out) as z:
        if z.testzip() or out.stat().st_size>=1000000:
            raise ValueError("Package check")
    print(len(files),out.stat().st_size)


if __name__=="__main__":
    pack(*map(Path,sys.argv[1:]))
