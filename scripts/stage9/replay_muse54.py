"""Offline S54 evidence audit. Use Python 3.11+, PyMuPDF and Pillow, no -O."""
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
import contextlib

SENT='88e5ec513ace8c232b49028103a664204c44316b64a346dd944bf61581a533e7'
RETURN='b6b624d87a23d75d918ccc20852f1119a2e377b2836f67e4f9c1de734ae4f7a1'
PROJECT='CP42_FFL_F_G'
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
            k=i.filename.removeprefix('costpilot-s54-return/')
            assert re.fullmatch('[a-zA-Z0-9_./-]+',k) and not k.startswith('/') and '..' not in k
            assert k not in files
            path=dst/k
            path.parent.mkdir(parents=True,exist_ok=True)
            content=z.read(i)
            path.write_bytes(content)
            files[k]=sha(content)
    return files


def trace_check(m, path):
    # S54-specific sufficient connectivity test. Every pad center must be a top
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
    assert len(lines)==26 and set(graph)==set(centers) and len(centers)==7
    assert sum(map(len,centers.values()))==len(pin_net)==24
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
                gridMM=0.0001,excluded=['pours','via paths'],nativeAirwires=[0,0])


def panels(native):
    saved={}
    tests={}
    canvases={}
    for path in native.glob('*.pdf'):
        k=path.stem
        with pymupdf.open(path) as doc:
            title=doc.metadata['title'].split(' | ')
            app='嘉立创EDA(专业版) - V4.1.128'
            label=PROJECT+'.'+PROJECT if k.startswith('schematic') else PROJECT
            assert title==(['开始页',app] if k=='closed' else [PROJECT,label,app])
            s=''.join(''.join(p.get_text().split()) for p in doc)
            # First print shortens the tab label. Full project identity is checked in the title above.
            assert '开始页' in s and ('CP42…' if k=='drc1' else PROJECT) in s
            raw=doc.metadata['creationDate'].replace("'","")
            saved[k]=datetime.strptime(raw,'D:%Y%m%d%H%M%S%z').astimezone(CN)
            if k in ('schematic','reopened','pcb'):
                image,=[i for i in doc[0].get_images() if i[2]>1200 and i[3]>700]
                canvases[k]=sha(doc.extract_image(image[0])['image'])
            if k.startswith('drc'):
                assert '全部(0)' in s and 'DRC检查完成，未发现问题检查项126项' in s
                assert '网络(7)' in s and '飞线(0)' in s
                tests[k]=re.search(r'检查时间2026-12-27([0-9:]{8})',s)[1]
            if k=='schematic_drc':
                assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0。' in s
                tests[k]=re.search(r'2026-12-27([0-9:]{8})\[信息\]:完成',s)[1]
    assert len(set(canvases.values()))==3
    def at(k):
        return datetime.fromisoformat('2026-12-27T'+tests[k]+'+08:00')
    assert (saved['schematic']<=at('schematic_drc')<=saved['schematic_drc']<saved['pcb']<=at('drc1')
            <=saved['drc1']<saved['closed']<saved['reopened']<=at('drc_after')<=saved['drc_after'])
    return dict(savedAt={k:v.isoformat() for k,v in sorted(saved.items())},checkedCN=tests,
                pcbChecks=[126,126],pcbIssues=[0,0],nets=[7,7],airwires=[0,0],schematicIssues=0,canvasSHA256=canvases)

def verify(sent,returned,root):
    s,d=root/'muse',root/'review'
    original=unpack(sent,SENT,s)
    received=unpack(returned,RETURN,d)
    manifest=(s/'SHA256SUMS').read_text('utf8').splitlines()
    assert len(manifest)==109 and len(received)==15
    for line in manifest:
        expected,name=line.split('  ',1)
        assert original[name]==expected
    log=(d/'test.log').read_text('utf-8-sig').splitlines()
    assert all(any(line.startswith('S%d MATCH'%i) for line in log) for i in range(46,55))
    work=(d/'workbench.log').read_text('utf-8-sig')
    assert all(t in work for t in ('BLOCKED DRIFT54','INSPECTED','OVER_BUDGET','CIRCUIT_CHANGED',
               'GENERATED file='+PROJECT+'.epro2','match=MATCH altered=BLOCKED REPLAY54'))
    early=(d/'check54.log').read_text('utf-8-sig')
    assert 'FileNotFoundError' in early and 'native/after.epro2' in early
    sys.path[:0]=[str(s/'scripts/stage9'),str(s/'brain')]
    from check54 import check, RECEIPT, NAME, SOURCE, m, strict
    from accept54 import b64, rpc, EXPENSIVE
    output=io.StringIO()
    with contextlib.redirect_stdout(output):
        check(d)
    assert 'MATCH S54 native structure' in output.getvalue()
    source=b64((s/'cases'/SOURCE).read_bytes())
    drift=b64((s/'cases/drift54.epro2').read_bytes())
    assert rpc(drift,'inspect')['reason']=='DRIFT54'
    before=rpc(source,'inspect')['info']
    assert before['file']=='CP42_TVL_F_G.epro2' and before['discardedFills']==2
    over=rpc(source,'preview',text=EXPENSIVE,boards=100,capUSD=140000)
    assert over['report']['headroom']==-11100 and over['report']['decision']=='OVER_BUDGET'
    rec=strict((d/RECEIPT).read_bytes())
    report=rec['report']
    assert report['source']==before and report['targetFile']==NAME and report['mainland']==12
    assert report['pins']['R11.2']==['MID1','OUT1'] and len(report['pins'])==10
    assert set(report['bom'])=={'C12','C21','R12','R23'} and report['headroom']==10100
    target=(d/NAME).read_bytes()
    assert sha(target)==rec['targetSHA256']
    bad=rpc(source,'replay',archive=b64(target),raw=(s/'cases/altered54.json').read_text('utf8'))
    assert bad['reason']=='REPLAY54' and bad['status']=='BLOCKED'
    with zipfile.ZipFile(io.BytesIO(target)) as archive:
        members={k:sha(archive.read(k)) for k in archive.namelist()}
    native=d/'native'
    reopened=rpc(b64((native/'after.epro2').read_bytes()),'inspect')
    assert reopened['status']=='INSPECTED' and reopened['info']['design']=='MATCH'
    assert reopened['info']['file']==NAME and reopened['info']['discardedFills']==2
    for side in ('schematic','pcb'):
        data=strict((native/(side+'.enet')).read_bytes())
        parts={v['props']['Designator']:v['props'] for v in data['components'].values()}
        assert len(parts)==12 and not {'R23','C12','R12'}.intersection(parts)
        for ref in ('C11','C21','R11','R21'):
            assert parts[ref]['Supplier']==('C285099' if ref[0]=='C' else 'C2906982')
    return dict(sentSHA256=SENT,returnSHA256=RETURN,files=received,manifest=109,
                project=PROJECT,members=members,originalCheck='MISSING_AFTER_AT_CHECK_TIME',
                recheck=output.getvalue().splitlines(),workbenchLog='MATCH',drift='BLOCKED',
                replay='MATCH',altered='BLOCKED',changedPins=report['pins'],brandMainland=12,
                priceUSD100=[13.71,12.99],budgetUSD=14,overBudgetUSD=15.11,comparison='CIRCUIT_CHANGED',
                nativeStructure='MATCH',reimport=reopened['info'],traces=trace_check(m,native/'after.epro2'),panels=panels(native),
                pending=['BROWSER_EVIDENCE','SCHEMATIC_TAB_AFTER_REOPEN'],
                status='PARTIAL',verifiedSavings=None,boardQuote='INCOMPLETE',allowPurchase=False,release=False)


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('python -B replay_muse54.py CostPilot_S54_Muse.zip Muse_return_S54.zip')
    def offline(event,args):
        if event.startswith('socket.'):
            raise RuntimeError('Offline only')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),Path(folder)),indent=2,sort_keys=True))
