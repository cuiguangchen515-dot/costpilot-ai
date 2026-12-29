"""Rebuild the S78 focused evidence kit using the exact original runtime."""
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pack66 import sha, write
from review78 import PIN


def read(path,pin):
    if sha(path.read_bytes())!=pin:
        raise ValueError(path.name)
    with zipfile.ZipFile(path) as z:
        return {k:z.read(k) for k in z.namelist() if k not in ('SHA256SUMS','S78_delta.bundle')}


def package(old,receipt,out):
    muse=read(old/'CostPilot_S78_Muse.zip','8f863c4bf1abb99a69dcb6f135b6fe1d6ccc1900d30418c4d0af5bcdf694aae9')
    dev=read(old/'CostPilot_S78_Development.zip','222b97af2ce7d21043eb99d97716c2377b89c3c8f5e1b3a3c8226692ec08d34d')
    if sha(receipt.read_bytes())!=PIN:
        raise ValueError('Expected the original S78 return')
    assert all(dev[k]==v for k,v in muse.items())
    with zipfile.ZipFile(receipt) as z:
        for k in ['led.epro2','led.json']:
            muse['samples/'+k]=z.read('costpilot-s78-return/exports/'+k)
    muse['00_START.md']=(ROOT/'docs/S78_R1.md').read_bytes()
    dev.update(muse)
    for k in ['docs/S78_REVIEW.md','docs/S78_R1.md','docs/V1_RELEASE.md','evidence99/close63.json',
              'evidence99/review78.json','scripts/stage9/pack78r1.py','scripts/stage9/review78.py']:
        dev[k]=(ROOT/k).read_bytes()
    dev['S78_review.bundle']=(out/'S78_review.bundle').read_bytes()
    write(muse,out/'CostPilot_S78_Muse_R1.zip',1000000)
    write(dev,out/'CostPilot_S78_Review.zip',1000000)


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=4:
        raise SystemExit('pack78r1.py build-directory Muse_return_S78.zip directory-with-bundle')
    package(*map(Path,sys.argv[1:]))
