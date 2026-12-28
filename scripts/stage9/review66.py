"""Review the original CP66 Muse return; native isolated-layer visuals remain separate."""
import contextlib
import io
import hashlib
import json
import re
import sys
import tempfile
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
import pymupdf

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check66

PIN='521776304c9dad3217d67e129f99887b581dde3a1822d58a9d847931fb575988'
TZ=timezone(timedelta(hours=8))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copper(pc):
    """Validate these specific solid fills and the circular clearances around off-net vias."""
    a=check66.a
    areas=dict(a.items(pc,'POUR'))
    vias=[v for _,v in a.items(pc,'VIA')]
    assert len(vias)==8
    out={}
    for key,value in a.items(pc,'POURED'):
        region=areas[json.loads(key)[1]]
        layer=region['layerId']
        assert layer not in out and a.POWER[layer]==region['netName']
        fill,=value['pourFill']
        assert fill['fill'] and fill['strokeWidth']==0
        border,*holes=fill['path']
        expected=region['path'][0]
        assert len(border)==len(expected) and all(
            x==y if isinstance(x,str) else abs(x*10-y)<.001 for x,y in zip(border,expected))
        rec=dict(net=region['netName'],innerPaths=len(holes))
        if layer==1:
            assert len(holes)==10
        else:
            seen=set()
            for h in holes:
                assert len(h)==10 and h[2:4]==h[6:8]==['ARC',180]
                assert h[:2]==h[-2:] and h[1]==h[5]
                x,y=(h[0]+h[4])*5,h[1]*10
                i,=[i for i,v in enumerate(vias) if abs(x-v['centerX'])<.001 and abs(y-v['centerY'])<.001]
                via=vias[i]
                assert i not in seen and (abs(h[4]-h[0])*10-via['viaDiameter'])*.0127>=.18
                seen.add(i)
            assert seen=={i for i,v in enumerate(vias) if v['netName']!=region['netName']}
            rec['offNetViaClearances']=len(seen)
        out[layer]=rec
    assert set(out)=={1,2,15,16}
    return {str(k):out[k] for k in (1,15,16,2)}


def evidence(root):
    native=root/'native'
    dates,drc={},{}
    for file in sorted(native.glob('*.pdf')):
        name=file.stem
        with pymupdf.open(file) as doc:
            meta=doc.metadata
            assert meta['title'].startswith('CP66_MCU_4L |') and meta['title'].endswith('V4.1.128')
            dates[name]=datetime.strptime(meta['creationDate'],"D:%Y%m%d%H%M%S+00'00'").replace(
                tzinfo=timezone.utc).astimezone(TZ).isoformat()
            s=''.join(''.join(page.get_text().split()) for page in doc)
            if name=='schematic_drc':
                assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0' in s
            if name=='layers':
                assert '顶层In1.CuIn2.Cu底层' in s and 'PCB类型:4普通板材' in s
            if name=='closed':
                assert '| 开始页 |' in meta['title']
            if name=='reopened':
                assert 'CP66_MCU_4L.CP66_MCU_4L' in meta['title']
            if name in ('drc1','drc_after'):
                m=re.search(r'DRC检查完成，未发现问题检查项126项检查用时[0-9:]+检查时间(\d{4}-\d\d-\d\d)(\d\d:\d\d:\d\d)',s)
                assert m and all(t in s for t in ('网络(9)','飞线(0)','全部(0)','4层板'))
                drc[name]=dict(time=m[1]+'T'+m[2]+'+08:00',checks=126,issues=0,nets=9,airwires=0)
    assert {'schematic','pcb','schematic_drc','layers'}<=dates.keys()
    assert drc['drc1']['time']<=dates['drc1']<dates['closed']<dates['reopened']<drc['drc_after']['time']<=dates['drc_after']
    return dict(version='4.1.128',schematicIssues=0,pcb=drc,pdfCreated=dates)


def replay(path):
    if not __debug__ or digest(path)!=PIN:
        raise ValueError('Expected the reviewed Muse_return_S66.zip and Python without -O')
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        archive.extractall(tmp)  # byte-pinned archive only
        root=Path(tmp)/'costpilot-s66-return'
        native=root/'native'
        with contextlib.redirect_stdout(io.StringIO()):
            check66.verify_exports(root)
            check66.verify_native(native)
        a=check66.a
        board=a.c.bridge.pcb_of(a.c.docs(native/'after.epro2'))
        pours=copper(board)
        tests=(root/'test.log').read_text('utf8')
        assert all(k in tests for k in ('MATCH 87 files','S64 MATCH 2L','S64 MATCH 4L','S65 MATCH','S66 MATCH'))
        log=(root/'workbench.log').read_text('utf8')
        assert all(k in log for k in ('qty99 confirmBtn=0','undo file: CP66_MCU_2L.epro2',
               'redo file: CP66_MCU_4L.epro2','请选择优化双层布局、改为四层板或改回双层板。',
               '200 套 · 已计价小计 14.7400 USD','100 套 · 已计价小计 8.5300 USD'))
        assert all('CP66_MCU_4L.epro2' in log.split(k)[-1].split('shot ')[0]
                   for k in ('six-layer result:','reopen:','reprice200:'))
        shots={}
        for k in ('all','top','in1','in2','bottom'):
            f=root/'shots'/(k+'.png')
            shots[k]=digest(f)
            assert 'pressed=true '+f.name+' '+str(f.stat().st_size)+' sha '+shots[k][:12] in log
        assert len(set(shots.values()))==5
        quotes={}
        import base64
        for mode,qty,amount in [('2L',100,85300),('4L',100,85300),('4L',200,147400)]:
            f=root/('CP66_MCU_'+mode+'.epro2')
            proj=a.recover(base64.b64encode(f.read_bytes()).decode(),qty)
            q=proj['quote']
            assert q['pricedSubtotal']==amount and len(q['missing'])==5
            assert q['boardQuote']=='INCOMPLETE' and q['fullTotal'] is None and q['verifiedSavings'] is None
            assert not proj['release'] and not q['allowPurchase']
            quotes[mode+'_'+str(qty)]=dict(partialUSD=f'{amount/10000:.4f}',missing=sorted(q['missing']),
                status=q['boardQuote'],lengthMm=proj['routes']['lengthMm'],fileSHA256=digest(f))
        return dict(stage='S64-S66',status='PARTIAL',release=False,returnSHA256=PIN,
                    exports='MATCH',workbenchViews=shots,quotes=quotes,pcbProject='CP66_MCU_4L',
                    nativeStructure='MATCH',enet='MATCH',fills=pours,checks=evidence(root),
                    nativeHashes={f.name:digest(f) for f in sorted(native.iterdir())},
                    manualReview='Both tabs -> Start only -> both tabs. Five workbench views checked.',
                    pending=['native isolated views of TOP, In1.Cu, In2.Cu, BOTTOM'])


if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('review66.py Muse_return_S66.zip')
    print(json.dumps(replay(Path(sys.argv[1])),indent=2))
