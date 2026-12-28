"""Rebuild S75 R1 using the pinned original builds, verified returns and local web build."""
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pack66 import sha, write


def original(path,digest):
    if sha(path.read_bytes()) != digest:
        raise ValueError(path.name)
    with zipfile.ZipFile(path) as z:
        return {k:z.read(k) for k in z.namelist() if k not in ('SHA256SUMS','S75_delta.bundle')}


def package(old,receipt,out):
    muse = original(old/'CostPilot_S75_Muse.zip','24c0e6636a11080745731c98cc89089f3ad6ae61863d00fdc61d73f24888f5f6')
    dev = original(old/'CostPilot_S75_Development.zip','4f89f7558aa1eb503b68cacb70fcb4a66ea304e9635fab58ed5a2df19ea89ba8')
    if sha(receipt.read_bytes()) != '9a3303dc94211950ffe2019afdcc08bdf6b163ec2a09b2fc57104edb8f1db846':
        raise ValueError('S75 return')
    with zipfile.ZipFile(receipt) as z:
        for name in ('two.epro2','four.epro2'):
            muse['samples/'+name]=z.read('costpilot-s75-return/exports/'+name)
    for k in ('brain/serve_studio.py','scripts/stage9/response75.py','web/studio.js','web/studio.css'):
        muse[k]=(ROOT/k).read_bytes()
    muse['00_START.md']=(ROOT/'docs/S75_R1.md').read_bytes()
    assert 'brain/OFFLINE_ONLY' in muse and b'overflow-anchor:none' in muse['web/studio.css']
    assert b'S75 R1' in muse['web/studio.js'] and b'getBoundingClientRect' in muse['web/studio.js']
    dev.update(muse)
    for k in ('docs/S75_R1.md','docs/S75_REVIEW.md','docs/V1_RELEASE.md','scripts/stage9/review75.py',
              'scripts/stage9/pack75r1.py','evidence99/review75.json'):
        dev[k]=(ROOT/k).read_bytes()
    for k in list(dev):
        if k.startswith('frontend/src/studio/'):
            dev[k]=(ROOT/k).read_bytes()
    dev['S75_R1.bundle']=(out/'S75_R1.bundle').read_bytes()
    write(muse,out/'CostPilot_S75_Muse_R1.zip',1000000)
    write(dev,out/'CostPilot_S75_Review.zip',1000000)


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=4:
        raise SystemExit('pack75r1.py directory-of-original-builds Muse_return_S75.zip output-with-bundle')
    package(*map(Path,sys.argv[1:]))
