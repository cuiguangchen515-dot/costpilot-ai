"""Verify S45's already-reviewed PDF canvases, log and the original return package."""
from pathlib import Path
import io
import json
import re
import sys
import zipfile

from replay_muse45 import Image, PROJECT, pymupdf, require, sha, verify

PDF = '90d3b68300ee272f9924afdf15dd1e4104f89d079b699225922022a4173a6dec'
# Pixel IDs refer to the visually checked native canvases, not PNG compression.
VIEWS = {
    'schematic': (1, 64, (1377, 823), '149f07f931b9ff33e941f7ad403627d342a6257eb7c4011c343946a26823a0a5'),
    'pcb': (3, 903, (1377, 847), '861015803ddf0def9b7c6092d86ef7eb1164343d0345bc60ae8758dbbad58391'),
}


def supplement(path):
    data = path.read_bytes()
    require(sha(data) == PDF, 'unreviewed supplement')
    views = {}
    with pymupdf.open(stream=data, filetype='pdf') as doc:
        require(len(doc) == 6, 'page count')
        for name, (page_num, ref, size, digest) in VIEWS.items():
            page = doc[page_num-1]
            require(PROJECT in page.get_text(), 'project mismatch')
            image = max(page.get_images(), key=lambda x:x[2]*x[3])
            require(image[0] == ref and image[2:4] == size, 'unexpected canvas')
            with Image.open(io.BytesIO(doc.extract_image(ref)['image'])) as canvas:
                require(canvas.size == size and sha(canvas.convert('RGB').tobytes()) == digest, 'pixels')
            views[name] = dict(page=page_num, xref=ref, size=list(size), rgbSHA256=digest)
        text = ''.join(doc[4].get_text().split())
        require(PROJECT in text and '图纸边界' in text, 'schematic project')
        times = re.findall(r'(\d{4}-\d\d-\d\d\d\d:\d\d:\d\d)\[信息\]', text)
        require(times == ['2026-12-2715:21:52']*2 and '开始设计规则检查' in text
                and '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0。' in text, 'schematic check')
    return dict(sha256=PDF, canvases=views, schematicDRC=dict(page=5, time='2026-12-27T15:21:52+08:00',
                fatal=0, errors=0, warnings=0, information=0, logEntries=2))


def close(sent, returned, pdf):
    proof = supplement(pdf)
    review = verify(sent, returned)
    maps = []
    with zipfile.ZipFile(returned) as z:
        for side in VIEWS:
            parts = json.loads(z.read('costpilot-s45-return/native/'+side+'.enet'))['components']
            maps.append({part['props']['Designator']+'.'+pin:info['net'] for part in parts.values()
                         for pin,info in part['pinInfoMap'].items()})
    require(maps[0] == maps[1] and len(maps[0]) == 28 and len(set(maps[0].values())) == 8, 'netlists')
    mid = sorted(pin for pin,net in maps[0].items() if net == 'MID1')
    require(mid == ['C11.1','R11.2','R12.1'], 'MID1')
    require(set(review['missing']) == {'native schematic full view','native PCB full view','native schematic check'},
            'review scope changed')
    review.update(missing=[], supplement=proof, mid1=mid, sampleAcceptance='PASS',
                  scope='CP42_TVL_H_G software and native EDA review', release=False)
    return review


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit('python -B close_s45.py CostPilot_S45_Muse.zip Muse_return_S45.zip CP42_TVL_H_G_evidence.pdf')
    def offline(event, args):
        if event.startswith('socket.'):
            raise RuntimeError('offline review only')
    sys.addaudithook(offline)
    print(json.dumps(close(*map(Path, sys.argv[1:])), indent=2, ensure_ascii=False))
