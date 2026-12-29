"""Rebuild the S51 audit and cross-check the later airwire panel. Python 3.11+."""
import json
import math
import re
import sys
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay_muse51 import CN, PROJECT, pymupdf, sha, verify

PDF = '6352106aaf88e6fc0984d0e41cb76045a3a88d12be7567a6df5ea37874f7dc6c'


def panel(data, previous):
    assert sha(data)==PDF
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        assert doc.metadata['title'].split(' | ')==[PROJECT,PROJECT,'嘉立创EDA(专业版) - V4.1.128']
        saved=datetime.strptime(doc.metadata['creationDate'].replace("'",""),'D:%Y%m%d%H%M%S%z').astimezone(CN)
        assert saved>datetime.fromisoformat(previous)
        text=''.join(doc[0].get_text().split())
    assert re.findall(r'飞线\((\d+)\)',text)==['0']
    assert re.findall(r'网络\((\d+)\)',text)==['8']
    names=re.findall(r'([A-Z][A-Z0-9]*)\(([0-9.]+)mil\)',text.split('网络(8)',1)[1].split('xNet(',1)[0])
    lengths={net:float(n) for net,n in names}
    assert len(names)==len(lengths)==8
    return dict(fileSHA256=PDF,pdfCreatedCN=saved.isoformat(),page=1,netCount=8,airwires=0,
                displayedMil=lengths,observedAt=None)


def close(sent,returned,pdf,root):
    evidence=verify(sent,returned,root)
    import mixed31 as mixed
    pcb=mixed.c.bridge.pcb_of(mixed.c.docs(root/'review/native/after.epro2'))
    supplemental=panel(pdf.read_bytes(),evidence['panels']['savedAt']['drc_after'])
    lengths=defaultdict(float)
    for _,edge in mixed.items(pcb,'LINE'):
        lengths[edge['netName']]+=math.hypot(edge['endX']-edge['startX'],edge['endY']-edge['startY'])
    assert {k:round(v,1) for k,v in lengths.items()}==supplemental['displayedMil']
    assert set(lengths)==set(evidence['traces']['padCentersMM'])
    assert evidence['traces']['nativeAirwires']==[None,None]
    assert evidence['panels']['pcbIssues']==[0,0] and evidence['panels']['pcbChecks']==[126,126]
    return dict(stage='S49-S51',project=PROJECT,scope='CP42_D_SAMPLE',status='PASS_WITH_LATER_AIRWIRE_PANEL',
                originalReturn=evidence,supplement=supplemental,
                calculatedMil={k:round(v,6) for k,v in lengths.items()},
                historicalAirwires=[None,None],verifiedSavings=None,boardQuote='INCOMPLETE',
                allowPurchase=False,release=False)


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=4:
        raise SystemExit('python -B close_s51.py CostPilot_S51_Muse.zip Muse_return_S51.zip airwires.pdf')
    def offline(event,args):
        if event.startswith('socket.'):
            raise RuntimeError('Offline only')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory() as temp:
        result=close(*map(Path,sys.argv[1:]),Path(temp))
        print(json.dumps(result,sort_keys=True,indent=2))
