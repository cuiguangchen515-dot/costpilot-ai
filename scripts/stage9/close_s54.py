"""Recheck the exact S54 archives offline. Visual findings are human-reviewed annotations."""
from datetime import datetime
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from replay_muse54 import CN, PROJECT, pymupdf, sha, verify

SUPPLEMENT = '6d3c7d060dcdb642147dad65ae68931c41a15f106728b3cd8be8dd99833c68be'


def inspect_final(path, previous):
    data = path.read_bytes()
    if sha(data) != SUPPLEMENT:
        raise ValueError('S54 supplement fingerprint mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        files = {n.removeprefix('s54-final-check/'): z.read(n)
                 for n in z.namelist() if not n.endswith('/')}
    pictures = sorted(k for k in files if k.endswith('.png'))
    assert len(files) == 13 and [k[:3] for k in pictures] == [f'{i:02d}_' for i in range(1, 12)]
    for key in pictures:
        with Image.open(io.BytesIO(files[key])) as im:
            assert im.format == 'PNG' and im.width == 1600 and im.height >= 1400
            im.verify()
    hashes = {k: sha(b) for k, b in files.items()}
    assert hashes[pictures[4]] == hashes[pictures[6]]
    assert len(set(hashes.values())) == 12
    stamps = []
    for name, label in [('closed_2039.pdf', '开始页'), ('reopened_2039.pdf', PROJECT+'.'+PROJECT)]:
        with pymupdf.open(stream=files[name], filetype='pdf') as doc:
            assert doc.metadata['title'].split(' | ') == [PROJECT, label, '嘉立创EDA(专业版) - V4.1.128']
            raw = doc.metadata['creationDate'].replace("'", "")
            stamps.append(datetime.strptime(raw, 'D:%Y%m%d%H%M%S%z').astimezone(CN))
            if name.startswith('reopened'):
                canvas, = [i for i in doc[0].get_images() if i[2] > 1200 and i[3] > 700]
                fingerprint = sha(doc.extract_image(canvas[0])['image'])
                assert fingerprint == previous['panels']['canvasSHA256']['schematic']
    assert datetime.fromisoformat(previous['panels']['savedAt']['drc_after']) < stamps[0] < stamps[1]
    return dict(archiveSHA256=SUPPLEMENT, files=hashes, uniqueScreens=10,
                closedCN=stamps[0].isoformat(), reopenedCN=stamps[1].isoformat(),
                schematicCanvasSHA256=fingerprint, simultaneousWithDRC=False,
                visualReviewOfPinnedFiles={
                    '01-04': 'D MATCH, 15.1100 over cap by 1.1100, FFL 12.9900 / 10 pins, cap 12 clears preview',
                    '05-07': 'FFL v2 / TVL v1 / FFL v2. 05 and 07 identical, no click timing inferred',
                    '08': '100 sets, USD 12.9900, comparison paused',
                    '09-11': 'FFL reopened, D inspected, record match then rejection clears match',
                    'pdf': 'Start only, then active schematic and green PCB tab. PCB title partly clipped.'
                })


def main():
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit('python -B close_s54.py SENT.zip RETURN.zip SUPPLEMENT.zip')

    def offline(event, args):
        if event.startswith('socket.'):
            raise RuntimeError('Offline only')

    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory() as root:
        previous = verify(Path(sys.argv[1]), Path(sys.argv[2]), Path(root))
        assert previous['pending'] == ['BROWSER_EVIDENCE', 'SCHEMATIC_TAB_AFTER_REOPEN']
        final = inspect_final(Path(sys.argv[3]), previous)
        report = dict(project=PROJECT, scope='S52-S54 CP42 D to E sample only',
                      initialReview=previous, supplement=final, resolved=previous['pending'],
                      status='PASS', pending=[], boardQuote='INCOMPLETE',
                      verifiedSavings=None, allowPurchase=False, release=False)
        print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
