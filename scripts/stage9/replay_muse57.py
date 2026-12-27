"""Offline S57 audit. Python 3.11+, PyMuPDF and Pillow. Do not use -O."""
from pathlib import Path
import sys, tempfile, hashlib, io, json, zipfile, re, contextlib, math
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from PIL import Image
import pymupdf

SENT="7626b6d889684a33de3b866f24baf30b5b81e92422f1538fd04ba09703985e2d"
RETURN="089b74671198701ee89b0d8a08e9185518655ad2fa9100e2af3d367d1a92581c"
CN=timezone(timedelta(hours=8))

def sha(b):
    return hashlib.sha256(b).hexdigest()

def load(path,pin,root):
    raw=path.read_bytes()
    if sha(raw)!=pin: raise ValueError('archive fingerprint mismatch')
    result={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        for entry in z.infolist():
            if entry.is_dir():continue
            k=entry.filename.removeprefix('costpilot-s57-return/')
            assert not k.startswith('/') and '..' not in k and k not in result and re.fullmatch('[A-Za-z0-9_./-]+',k)
            out=root/k
            out.parent.mkdir(parents=True,exist_ok=True)
            content=z.read(entry)
            out.write_bytes(content)
            result[k]=sha(content)
    return result

def trace_check(m, path):
    # S57-specific sufficient connectivity test. Every pad center must be a top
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
    assert len(lines)==39 and set(graph)==set(centers) and len(centers)==10
    assert sum(map(len,centers.values()))==len(pin_net)==36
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




def panels(root):
    clocks={}
    tests={}
    canvases={}
    for f in root.glob('*.pdf'):
        k=f.stem
        with pymupdf.open(f) as doc:
            assert doc.metadata['title'].startswith('CP42_FFLT_H_G | ') and doc.metadata['title'].endswith('V4.1.128')
            clocks[k]=datetime.strptime(doc.metadata['creationDate'].replace("'",""),'D:%Y%m%d%H%M%S%z').astimezone(CN).isoformat()
            text=''.join(''.join(p.get_text().split()) for p in doc)
            if k in ('schematic','reopened','pcb'):
                canvas,=[i for i in doc[0].get_images() if i[2]>1200 and i[3]>700]
                canvases[k]=sha(doc.extract_image(canvas[0])['image'])
            if k.startswith('drc'):
                assert all(v in text for v in ('全部(0)','网络(10)','飞线(0)','DRC检查完成，未发现问题检查项126项'))
                tests[k]=re.search(r'检查时间2026-12-27([0-9:]{8})',text)[1]
            if k=='schematic_drc':
                assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0。' in text
    assert canvases['schematic']==canvases['reopened']!=canvases['pcb']
    assert clocks['drc1']<clocks['closed']<clocks['reopened']<clocks['drc_after']
    assert tests['drc1']<'21:20:38'<'21:21:04'<tests['drc_after']
    return dict(savedAt=clocks,checkedCN=tests,canvasSHA256=canvases,pcbChecks=[126,126],pcbIssues=[0,0],
                nets=[10,10],airwires=[0,0],schematicIssues=0)

def verify(sent,returned,root):
    s,d=root/'sent',root/'data'
    src=load(sent,SENT,s)
    files=load(returned,RETURN,d)
    manifest=(s/'SHA256SUMS').read_text('utf8').splitlines()
    assert len(manifest)==114 and all(src[k]==v for v,k in (l.split('  ',1) for l in manifest))
    test=(d/'test.log').read_text('utf-8-sig')
    assert all('S%d MATCH'%i in test for i in range(46,58))
    assert 'PENDING native files' in (d/'check57.log').read_text('utf-8-sig')
    assert len(list((d/'shots').glob('*.png')))==22
    for path in (d/'shots').glob('*.png'):
        with Image.open(path) as im: im.verify()
    log=(d/'workbench.log').read_text('utf-8-sig')
    pieces=log.split('SHOT ')
    blocks={int(n[:2]):b for b,n in zip(pieces,pieces[1:])}
    checks={1:'S54 原件匹配',2:'保留原设计',3:'-0.2800 USD',5:'超出 0.4100 USD',6:'-0.5600 USD',
            8:'余量 0.1500 USD',9:'CP42_FFLT_H_G.epro2',11:'R42　C115324',12:'IN3 → TAP3',13:'修改混合板 · V1',
            14:'修改混合板 · V2',15:'元件合计 17.8500 USD',17:'CP42_FFLT_H_G.epro2',18:'S54 原件匹配',
            19:'改板记录匹配',20:'改板记录复核失败'}
    for i,t in checks.items():assert t in blocks[i],(i,t)
    assert all('确认生成改板副本' not in blocks[i] for i in (2,4,5,7))
    assert '改板记录匹配' not in blocks[20] and '电路已变，暂停降本比较' in blocks[15]
    sys.path[:0]=[str(s/'scripts/stage9'),str(s/'brain')]
    from check57 import check, m, NAME, RECEIPT
    from accept57 import call, b64, SOURCE
    buf=io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert check(d,s/'cases')
    archive=b64((d/NAME).read_bytes())
    bad=call(b64((s/'cases'/SOURCE).read_bytes()),'replay',archive=archive,raw=(s/'cases/altered57.json').read_text('utf8'))
    assert bad['reason']=='REPLAY54'
    parsed=m.recover(archive)
    receipt=json.loads((d/RECEIPT).read_bytes())
    with zipfile.ZipFile(d/NAME) as z: members={k:sha(z.read(k)) for k in z.namelist()}
    return dict(status='PASS',scope='S55-S57 FFL to FFLT only',sentSHA256=SENT,returnSHA256=RETURN,
        files=files,manifest=114,project=NAME,members=members,recheck=buf.getvalue().splitlines(),
        originalCheck='PENDING_BEFORE_EXPORT',panels=panels(d/'native'),traces=trace_check(m,d/'native/after.epro2'),
        screenshots=22,manualReview='Start page only, then both icons visible. PCB title clipped. R42 selected, CH3 clears selection.',
        altered='BLOCKED',originMainland=parsed['origin']['mainland'],priceUSD100=[12.99,18.41,17.85],
        sameFunctionDelta=receipt['report']['sameFunctionDelta'],unitScale=10000,
        boardQuote='INCOMPLETE',verifiedSavings=None,allowPurchase=False,release=False)

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:raise SystemExit('Use two original archives without -O')
    def offline(event,args):
        if event.startswith(('socket.','subprocess.')):raise RuntimeError('offline verification')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),Path(work)),indent=2,sort_keys=True))
