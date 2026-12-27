"""Package only the explicitly named S42 evidence. No upload or source modification."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import sys

NAMES = "schematic schematic_drc pcb drc1 closed reopened drc2 previous391 hash".split()
TYPES = {".pdf":b"%PDF-", ".png":b"\x89PNG\r\n\x1a\n", ".jpg":b"\xff\xd8\xff", ".jpeg":b"\xff\xd8\xff"}


def collect(root):
    base=root/"evidence"
    if not base.is_dir() or base.resolve().parent!=root.resolve():
        raise SystemExit("Create a local evidence directory beside collect.py")
    files={}
    found=set()
    for f in sorted(base.iterdir()):
        if not f.is_file() or f.is_symlink() or f.resolve().parent!=base.resolve():
            continue
        if f.name=="notes.txt":
            files[f.name]=f.read_bytes()
            continue
        ext=f.suffix.lower()
        if f.stem not in NAMES or ext not in TYPES:
            print("Skipped",f.name)
            continue
        data=f.read_bytes()
        if not data.startswith(TYPES[ext]):
            print("Invalid file signature",f.name)
            continue
        files[f.name]=data
        found.add(f.stem)
    print("Not separately supplied:",", ".join(k for k in NAMES if k not in found) or "none")
    if not found:raise SystemExit("No evidence images or PDF found")
    files["SHA256SUMS"]="".join(sha256(data).hexdigest()+"  "+n+"\n" for n,data in files.items()).encode()
    out=root/"Muse_S42_evidence.zip"
    if out.exists():raise SystemExit("Output already exists. Keep it and use a fresh directory.")
    with ZipFile(out,"x",8,compresslevel=9) as z:
        for name,data in files.items():z.writestr(name,data)
    with ZipFile(out) as z:
        if z.testzip() or set(z.namelist())!=set(files):raise SystemExit("Check ZIP")
    print(out.name,out.stat().st_size,"bytes | manual review required | release=false")


if __name__=="__main__":
    collect(Path(__file__).resolve().parent)
