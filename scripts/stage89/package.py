import hashlib, json, shutil, zipfile, sys
from pathlib import Path


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def package(prior,html,variants,folder,out):
    root=Path(__file__).resolve().parent
    folder.mkdir()
    for p in (prior/'check_files.py',prior/'SOURCES.txt',root/'00_Muse.txt',root/'01_review.txt',root/'collect89.py',html):
        shutil.copyfile(p,folder/p.name)
    want={p.name:sha(p) for p in variants.glob('*/CP89_*') if p.suffix in ('.zip','.epro2')}
    if len(want)!=8:
        raise ValueError('EXPECTED_EIGHT')
    (folder/'expected.json').write_bytes(json.dumps(want,indent=2,sort_keys=True).encode())
    files=sorted(folder.iterdir())
    listing=folder/'SHA256SUMS.txt'
    listing.write_bytes(''.join(sha(f)+'  '+f.name+'\n' for f in files).encode())
    with zipfile.ZipFile(out,'x') as z:
        for f in [listing]+files:
            z.writestr(zipfile.ZipInfo(f.name,(2026,12,18,0,0,0)),f.read_bytes(),compress_type=8)
    with zipfile.ZipFile(out) as z:
        if z.testzip() is not None:
            raise ValueError('CRC')
    print(out,sha(out),out.stat().st_size)


if __name__=='__main__':
    package(*map(Path,sys.argv[1:]))
