"""Offline return check. DRC and tab evidence are independently reviewed."""
import base64
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'brain')]
from accept51 import NAME, RECEIPT, call, x
from check33 import verify_one
from providers import strict
from reentry22 import normalized
import header40

m=x.mixed


def check(folder):
    raw = (folder/NAME).read_bytes()
    receipt = strict((folder/RECEIPT).read_bytes())
    archive = base64.b64encode(raw).decode()
    final = m.recover(archive)
    assert final['file']==NAME and receipt['cap']=='170'
    sample = HERE.parents[1]/'cases'
    assert receipt['base']==strict((sample/'S48_CP42_TVL_H_G.epro2_record.json').read_bytes())
    assert receipt['addon']==strict((sample/'demo51.json').read_bytes())
    replay = call(archive,'replay',receipt)
    assert replay['status']=='MATCH' and replay['sha256']==final['sha256']
    report = replay['report']
    assert report['source']=='DEMO' and report['boards']==100 and report['delta']==-60000
    assert report['alternative']['total']==1670000 and report['mainland']==14
    print('MATCH S51 | D download + receipt | DEMO 173 -> 167 | 14/14 mainland brands | release=false')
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
    print('MATCH S51 native structure | review DRC, diagrams and tabs separately')


if __name__=='__main__':
    if not __debug__: raise SystemExit('No -O')
    check(Path(sys.argv[1]))
