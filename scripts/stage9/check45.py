"""Offline return check. DRC and tab evidence are independently reviewed."""
import base64
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'brain')]
from accept45 import ask, EDIT, m
from check33 import verify_one
from providers import strict
from reentry22 import normalized
import header40


def check(folder):
    def project(name):
        path=folder/name
        assert path.stat().st_size<=800000
        obj=m.recover(base64.b64encode(path.read_bytes()).decode())
        assert obj['file']==name
        return obj
    start=project('CP42_FVL_Y_N.epro2')
    final=project('CP42_TVL_H_G.epro2')
    receipt=strict((folder/('S45_'+final['file']+'_budget.json')).read_bytes())
    assert ask(final, receipt=receipt)['status']=='MATCH', 'receipt mismatch'
    report=receipt['report']
    assert report['beforeSHA256']==start['sha256'] and report['sourceSpec']==start['spec']
    assert (report['boards'],report['budget'],report['before'],report['edited'],report['final'])==(100,140000,126600,137200,131500)
    assert report['targetSpec']==ask(start,EDIT)['report']['targetSpec']
    print('MATCH S45 | both downloads + receipt | 12.6600 -> 13.7200 -> 13.1500 USD | release=false')
    native=folder/'native'
    if not native.exists():
        print('PENDING native return, both DRC panels and tabs')
        return
    verify_one(native,final['spec'])
    doc=m.c.docs(native/'after.epro2')
    assert normalized(doc)==normalized(m.compose(final['spec'])), 'native drift'
    pcb=m.c.bridge.pcb_of(doc)
    assert header40.inspect(doc,final['rows'],m.c.pin_map(pcb))==final['connectors']
    areas=dict(m.items(pcb,'POUR'))
    fills=m.items(pcb,'POURED')
    assert len(fills)==2 and {areas[json.loads(k)[1]]['layerId'] for k,v in fills
        if v['pourFill'] and areas[json.loads(k)[1]]['netName']=='GND'}=={1,2}
    print('MATCH S45 native structure | review DRC, diagrams and tabs separately')


if __name__=='__main__':
    if not __debug__: raise SystemExit('No -O')
    check(Path(sys.argv[1]))
