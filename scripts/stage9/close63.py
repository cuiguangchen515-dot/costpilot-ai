"""Replay CP63 native review and five specific browser views. Python 3.11+, PyMuPDF."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pymupdf
from review63 import NETS, digest, review

ROOT = Path(__file__).resolve().parents[2]
PIN = '052a24d4801b94900f9e770a9c78dcd3f3e060373900518e87fab8d362e9379d'


def sample(pix, geom):
    """Outline measured in these 690 x 284 images. Coordinates in mm."""
    def xy(x,y):
        return int(210.91+x*6.386), int(56.4+y*6.386)

    pads, hits = [], []
    for ref, _, x, y, *_ in geom['pads']:
        r,g,b = pix.pixel(*xy(x,y))[:3]
        if r > 210 and g > 155 and b < 150:
            pads.append(ref)
    for i,(x,y,u,v,_,net,_) in enumerate(geom['lines']):
        if net not in NETS:
            continue
        a,b = xy((x+u)/2,(y+v)/2)
        pixels = (pix.pixel(a+dx,b+dy) for dx in (-1,0,1) for dy in (-1,0,1))
        if any(g > 175 and g-r > 45 and blue > 140 for r,g,blue in pixels):
            hits.append(i)
    return sorted(pads), hits


def check_images(z, geom, expected):
    entries = [net+'.png' for net in NETS]
    assert sorted(z.namelist()) == sorted(entries + ['SHA256SUMS'])
    assert z.testzip() is None
    manifest = z.read('SHA256SUMS').decode('ascii').splitlines()
    assert len(manifest) == len(entries)
    pins, checks = set(), {}
    for net in NETS:
        name = net+'.png'
        raw = z.read(name)
        pin = hashlib.sha256(raw).hexdigest()
        assert pin+'  '+name in manifest and pin not in pins
        pins.add(pin)
        pix = pymupdf.Pixmap(raw)
        assert (pix.width,pix.height,pix.n)==(690,284,3)
        pads, hits = sample(pix,geom)
        assert pads == sorted(ref for ref,n,*_ in geom['pads'] if n==net) == expected[net]['pads'], name
        assert hits == [i for i,row in enumerate(geom['lines']) if row[5]==net], name
        assert len(hits) == expected[net]['tracks']
        checks[net] = dict(sha256=pin,pads=pads,traceMidpoints=len(hits))
    return checks


def close(original,supplement):
    if not __debug__ or digest(supplement)!=PIN:
        raise ValueError('Use the reviewed Muse_return_S63_Focus.zip and Python without -O')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'geometry.json'
        first = review(original,path)
        geom = json.loads(path.read_bytes())
    assert first == json.loads((ROOT/'evidence99/review63.json').read_bytes())
    assert len(geom['pads'])==28 and sum(row[5] in NETS for row in geom['lines'])==13
    expected = json.loads((ROOT/'evidence99/focus63.json').read_bytes())
    with zipfile.ZipFile(supplement) as z:
        checks = check_images(z,geom,expected)
    return dict(stage='S61-S63',scope='CP63 MCU ADC to LED, native LED only',
                status='PASS',release=False,originalSHA256=first['returnSHA256'],
                supplementSHA256=PIN,offline=first['offline'],downloads=first['downloads'],
                native=first['native'],quotes=first['quotes'],focusBrowser='MATCH',
                focus=checks,padStates=28*len(checks),traceMidpointStates=13*len(checks),
                observation='Selection labels and board views reviewed visually. Pixel checks use fixed image geometry.')


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('close63.py Muse_return_S63.zip Muse_return_S63_Focus.zip')
    print(json.dumps(close(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
