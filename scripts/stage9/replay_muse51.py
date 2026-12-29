"""Offline S51 evidence audit. Use Python 3.11+, PyMuPDF and Pillow, no -O."""
import base64
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import pymupdf
from PIL import Image

SENT='c52cc3ad9ce584d80bb57a11548c5b3bae5385de68bf45feaa16737882da9659'
RETURN='63e3eeb8633331e6063b49c4600d9e367e6ad2843345b21d6835d76212923a8d'
PROJECT='CP42_TVL_F_G'
CN=timezone(timedelta(hours=8))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(src, expected, dst):
    data=src.read_bytes()
    assert sha(data)==expected, src
    files={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        for i in z.infolist():
            if i.is_dir():
                continue
            k=i.filename.removeprefix('costpilot-s51-return/')
            assert re.fullmatch('[a-zA-Z0-9_./-]+',k) and not k.startswith('/') and '..' not in k
            assert k not in files
            path=dst/k
            path.parent.mkdir(parents=True,exist_ok=True)
            content=z.read(i)
            path.write_bytes(content)
            files[k]=sha(content)
    return files


def trace_check(m, path):
    # S51-specific sufficient connectivity test. Every pad center must be a top
    # track endpoint. No inferred paths through copper fills, vias or overlaps.
    doc=m.c.docs(path)
    pcb=m.c.bridge.pcb_of(doc)
    pin_net=m.c.pin_map(pcb)
    graph=defaultdict(lambda:defaultdict(set))
    def xy(x,y):
        return (round(x*0.0254,4),round(y*0.0254,4))
    lines=list(m.items(pcb,'LINE'))
    for _,line in lines:
        assert line['width']>0 and line['layerId']==1
        a=xy(line['startX'],line['startY'])
        b=xy(line['endX'],line['endY'])
        g=graph[line['netName']]
        g[a].add(b)
        g[b].add(a)
    centers=defaultdict(dict)
    for ref,(part,attrs) in m.c.attrs(pcb).items():
        assert part['layerId']==1
        angle=math.radians(part['angle'])
        cs,sn=math.cos(angle),math.sin(angle)
        for _,pad in m.items(doc[('FOOTPRINT',attrs['Footprint'])],'PAD'):
            assert pad['layerId']==1 and not pad.get('padOffsetX') and not pad.get('padOffsetY')
            key=ref+'.'+pad['num']
            x,y=pad['centerX'],pad['centerY']
            point=xy(part['x']+x*cs-y*sn,part['y']+x*sn+y*cs)
            net=pin_net[key]
            assert point in graph[net], (key,point)
            centers[net][key]=point
    assert len(lines)==30 and set(graph)==set(centers) and len(centers)==8
    assert sum(map(len,centers.values()))==len(pin_net)==28
    for net,pads in centers.items():
        visited=set()
        queue=[next(iter(pads.values()))]
        while queue:
            node=queue.pop()
            if node not in visited:
                visited.add(node)
                queue.extend(graph[net][node]-visited)
        assert set(pads.values())<=visited and set(graph[net])==visited,net
    return dict(connectedNets=len(centers),topLayerTracks=len(lines),padCentersMM=centers,
                gridMM=0.0001,excluded=['pours','via paths'],nativeAirwires=[None,None])


def panels(native):
    saved={}
    tests={}
    canvases={}
    for path in native.glob('*.pdf'):
        k=path.stem
        with pymupdf.open(path) as doc:
            title=doc.metadata['title'].split(' | ')
            expected='开始页' if k=='closed' else PROJECT+'.'+PROJECT if k.startswith('schematic') or k=='reopened' else PROJECT
            assert title==[PROJECT,expected,'嘉立创EDA(专业版) - V4.1.128']
            s=''.join(''.join(p.get_text().split()) for p in doc)
            assert '开始页' in s and PROJECT in s
            raw=doc.metadata['creationDate'].replace("'","")
            saved[k]=datetime.strptime(raw,'D:%Y%m%d%H%M%S%z').astimezone(CN)
            if k in ('schematic','reopened','pcb'):
                image,=[i for i in doc[0].get_images() if i[2]>1200 and i[3]>700]
                canvases[k]=sha(doc.extract_image(image[0])['image'])
            if k.startswith('drc'):
                assert '全部(0)' in s and 'DRC检查完成，未发现问题检查项126项' in s
                assert '飞线(' not in s
                tests[k]=re.search(r'检查时间2026-12-27([0-9:]{8})',s)[1]
            if k=='schematic_drc':
                assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0。' in s
                tests[k]=re.search(r'2026-12-27([0-9:]{8})\[信息\]:完成',s)[1]
    assert canvases['schematic']==canvases['reopened']
    def at(k):
        return datetime.fromisoformat('2026-12-27T'+tests[k]+'+08:00')
    assert (saved['schematic']<=at('schematic_drc')<=saved['schematic_drc']<saved['pcb']<=at('drc1')
            <=saved['drc1']<saved['closed']<saved['reopened']<=at('drc_after')<=saved['drc_after'])
    return dict(savedAt={k:v.isoformat() for k,v in sorted(saved.items())},checkedCN=tests,
                pcbChecks=[126,126],pcbIssues=[0,0],schematicIssues=0,canvasSHA256=canvases)

def verify(sent,returned,root):
    import contextlib
    s,d=root/'muse',root/'review'
    original=unpack(sent,SENT,s)
    received=unpack(returned,RETURN,d)
    manifest=(s/'SHA256SUMS').read_text('utf8').splitlines()
    assert len(manifest)==103 and len(received)==31
    for line in manifest:
        expected,name=line.split('  ',1)
        assert original[name]==expected
    logs=(d/'offline-test.txt').read_text('utf-8-sig').splitlines()
    assert all(any(line.startswith('S%d MATCH'%i) for line in logs) for i in range(46,52))
    lines=(d/'workbench-log.txt').read_text('utf-8-sig').splitlines()
    pictures={k for k in received if k.startswith('shots/')}
    assert len(pictures)==16 and pictures=={'shots/'+line[5:]+'.png' for line in lines if line.startswith('shot ')}
    for name in pictures:
        with Image.open(d/name) as im:
            im.verify()
    for line in ('S51 title: true','main still C: true','p2 reopened D: true',
                 'after cap change download D visible: false','download D visible before confirm: false',
                 'cap166 preview gone check confirm btn: false','step5 altered kw 失败:true 匹配残留:false'):
        assert line in lines
    for key,token in [('cap166 trial:', '两版都超出整批上限'),('tie173:', '保留 C 版'),
                      ('missing51.json:', '贴装 · 未填费用'),('short51.json:', 'C2906982 · 库存不足'),
                      ('wrong_day51.json:', '条件或基础记录不一致'),('demo51:', '167.0000'),
                      ('step5 match:', '换料记录匹配'),('step5 altered:', '换料记录复核失败')]:
        row=next(line for line in lines if line.startswith(key))
        assert token in row, key
        if key=='step5 altered:':
            assert '换料记录匹配' not in row and '167.0000' not in row
    sys.path[:0]=[str(s/'scripts/stage9'),str(s/'brain')]
    from check51 import check, RECEIPT, NAME, m, strict
    from accept51 import call
    with contextlib.redirect_stdout(io.StringIO()):
        check(d)
    rec=strict((d/RECEIPT).read_bytes())
    tpl=strict((d/'S51_CP42_TVL_H_G.epro2_template.json').read_bytes())
    assert call(rec['baseArchive'],'template',rec['base'])['template']==tpl
    assert rec['report']['headroom']==30000 and rec['report']['componentUSD']==137100
    assert rec['report']['current']['total']==1730000 and rec['report']['alternative']['total']==1670000
    data=(d/NAME).read_bytes()
    assert sha(data)==rec['finalSHA256']
    altered=strict((s/'cases/altered51.json').read_bytes())
    reject=call(base64.b64encode(data).decode(),'replay',altered)
    assert reject['status']=='BLOCKED' and reject['reason']=='CHOICE_MATCH'
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members={k:sha(z.read(k)) for k in z.namelist()}
    native=d/'native'
    refs=['R11','R12','R21','R23']
    for name in ('pcb','schematic'):
        obj=strict((native/(name+'.enet')).read_bytes())
        parts=[v['props'] for v in obj['components'].values()]
        assert len(parts)==14
        assert sorted(v['Designator'] for v in parts if v['Supplier']=='C2906982' and
                      v['Nominal']=='10k' and v['Value']=='FRC0603F1002TS')==refs
    return dict(sentSHA256=SENT,returnSHA256=RETURN,files=received,manifest=103,shots=16,
                template='MATCH',replay='MATCH',altered='BLOCKED',members=members,
                nativeStructure='MATCH',changedRefs=refs,brandMainland=14,
                traces=trace_check(m,native/'after.epro2'),panels=panels(native),
                demoCNY100=[173,167],verifiedSavings=None,boardQuote='INCOMPLETE',
                nativeAirwireEvidence='UNREPORTED',allowPurchase=False,release=False)


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('python -B replay_muse51.py CostPilot_S51_Muse.zip Muse_return_S51.zip')
    def offline(event,args):
        if event.startswith('socket.'):
            raise RuntimeError('Offline only')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),Path(directory)),indent=2,sort_keys=True))
