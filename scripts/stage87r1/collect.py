"""Local-only archive of one explicit return directory, never overwrite an existing ZIP."""
from pathlib import Path
import hashlib,zipfile,sys,json
def collect(root):
    if root.is_symlink() or root.name!='return87r1':raise ValueError('Use the dedicated return87r1 folder')
    root=root.resolve(strict=True)
    files=[]
    for p in sorted(root.rglob('*')):
        if p.is_symlink() or not p.resolve().is_relative_to(root):raise ValueError('Unexpected link')
        if p.is_file():files.append(p)
    if not (root/'01_review.txt').is_file() or not (root/'check.json').is_file():raise ValueError('Missing review or batch log')
    out=root.parent/'Muse_return_S87_R1.zip'
    with zipfile.ZipFile(out,'x',8) as z:
        for p in files:z.write(p,p.relative_to(root.parent))
    with zipfile.ZipFile(out) as z:
        if z.testzip() is not None or len(files)!=len(z.namelist()):raise ValueError('ZIP integrity')
        for p in files:
            if z.read(p.relative_to(root.parent).as_posix())!=p.read_bytes():raise ValueError('Changed during packing')
    print(out.name,len(files),'files',out.stat().st_size,'bytes',hashlib.sha256(out.read_bytes()).hexdigest())
if __name__=='__main__':collect(Path(sys.argv[1]))
