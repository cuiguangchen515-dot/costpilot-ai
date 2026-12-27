"""Offline acceptance of CP42 native import, edits, replay and negative cases."""
import base64
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(Path(__file__).resolve().parent)]
import native54 as n
import studio

SOURCE='S51_D_after.epro2'
PIN='5b3a62d70f61739bb805ab14bc1e3f132887e29a6cec3aa8410bb1a9566b65e0'
NAME='CP42_FFL_F_G.epro2'
RECEIPT='S54_'+NAME+'_edit.json'
EDIT='把CH1改成一级低通，把CH2改成一级低通'
EXPENSIVE='把CH2改成两级低通'


def b64(data):
    return base64.b64encode(data).decode()


def rpc(source,action,**kw):
    body=dict(op='native54',action=action,source=source,**kw)
    data=json.dumps(body,ensure_ascii=False).encode()
    assert len(data)<=1080000
    reply=json.loads(json.dumps(studio.handle_reopen(data)))
    assert reply['release'] is False
    return reply


def repack(raw,change=False):
    buf=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as z,zipfile.ZipFile(buf,'w',8) as out:
        for path in z.namelist():
            data=z.read(path)
            if change and path.endswith('.epru'):
                edited=data.replace(b'"startX":120.0787401',b'"startX":125.0787401',1)
                assert data!=edited
                data=edited
            out.writestr(path,data)
    return buf.getvalue()


def blocked(answer,reason):
    assert answer['status']=='BLOCKED' and answer['reason']==reason and 'project' not in answer,answer.get('reason')


def tests(folder,out=None):
    raw=(folder/SOURCE).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==PIN
    source=b64(raw)
    opened=rpc(source,'inspect')
    assert opened['status']=='INSPECTED',opened
    info=opened['info']
    assert info['historical']['supplement']['airwires']==0 and info['discardedFills']==2
    assert info['counts']['pins']==28 and info['counts']['nets']==8
    assert [i['airwires'] for i in info['historical']['rounds']]==[None,None]
    other=b64(repack(raw))
    assert other!=source and rpc(other,'inspect')['info']['historical'] is None
    drift=repack(raw,True)
    blocked(rpc(b64(drift),'inspect'),'DRIFT54')
    blocked(rpc(source,'inspect',extra=1),'FIELDS')
    blocked(rpc('!!!!','inspect'),'IMPORT54')
    print('S52 MATCH | native return, 28 pins, 8 nets, historical airwires separate, repack, moved trace rejected',flush=True)

    request=dict(text=EDIT,boards=100,capUSD=140000)
    above=dict(request,text=EXPENSIVE)
    over=rpc(source,'preview',**above)
    assert over['report']['headroom']==-11100 and over['report']['decision']=='OVER_BUDGET'
    blocked(rpc(source,'confirm',ticket=over['ticket'],**above),'BUDGET54')
    preview=rpc(source,'preview',**request)
    report=preview['report']
    assert report['decision']=='READY' and 'project' not in preview
    assert (report['sourcePrice'],report['targetPrice'],report['headroom'])==(137100,129900,10100)
    assert report['comparison']=='CIRCUIT_CHANGED' and report['verifiedSavings'] is None
    assert not report['allowPurchase'] and report['boardQuote']=='INCOMPLETE'
    assert set(report['bom'])=={'C12','C21','R12','R23'} and len(report['pins'])==10
    assert report['pins']['R11.2']==['MID1','OUT1'] and report['pins']['C21.1']==[None,'OUT2']
    assert report['counts']['parts']==report['mainland']==12
    blocked(rpc(source,'confirm',ticket=preview['ticket'],**dict(request,capUSD=150000)),'STALE54')
    blocked(rpc(source,'preview',**dict(request,text='把CH2改成二分压')),'NO_CHANGE')
    blocked(rpc(source,'preview',**dict(request,text='10k电阻改用国巨')),'EDIT54')
    blocked(rpc(source,'preview',**dict(request,boards=True)),'COUNT54')
    print('S53 MATCH | cap, no change, stale, 4 BOM refs, 10 pin changes, cost comparison suspended',flush=True)
    issued=rpc(source,'confirm',ticket=preview['ticket'],**request)
    assert issued['status']=='GENERATED',issued.get('reason')
    dest=issued['project']
    receipt=issued['receipt']
    assert dest['file']==NAME and dest['native']['status']=='PENDING'
    assert dest['counts']['pins']==24 and dest['counts']['nets']==7
    assert dest['origin']['allMainland'] and receipt['report']==report
    assert issued['previous']['spec']['lanes']=='TVL' and dest['spec']['lanes']=='FFL'
    def replay(obj,project=dest,src=source):
        return rpc(src,'replay',archive=project['archive'],raw=json.dumps(obj))
    matched=replay(receipt)
    assert matched['status']=='MATCH' and matched['report']==report
    changed=deepcopy(receipt)
    changed['report']['targetPrice']=1
    changed['ticket']=n.digest(changed['report'])
    blocked(replay(changed),'REPLAY54')
    blocked(replay(receipt,issued['previous']),'REPLAY54')
    blocked(replay(receipt,src=other),'REPLAY54')
    assert (folder/SOURCE).read_bytes()==raw
    print('S54 MATCH | new CP42 copy, 12 parts, 24 pins, 7 nets, wrong source/target and altered price rejected',flush=True)
    if out:
        out.mkdir(exist_ok=True,parents=True)
        (out/NAME).write_bytes(base64.b64decode(dest['archive']))
        (out/'drift54.epro2').write_bytes(drift)
        for name,data in [(RECEIPT,receipt),('altered54.json',changed),
                          ('fixture54.json',dict(source=source,opened=opened,over=over,preview=preview,issued=issued,matched=matched))]:
            (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'cases',Path(sys.argv[2]) if len(sys.argv)>2 else None)
