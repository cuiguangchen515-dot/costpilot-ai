"""Offline return check. DRC and tab evidence are independently reviewed."""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'brain')]
from accept54 import NAME, RECEIPT, SOURCE, PIN, EDIT, rpc, b64, n
from check33 import verify_one
from providers import strict
from reentry22 import normalized
import header40

m=n.m


def check(folder,cases=HERE.parents[1]/'cases'):
    raw=(folder/NAME).read_bytes()
    receipt=strict((folder/RECEIPT).read_bytes())
    archive=b64(raw)
    final=m.recover(archive)
    assert final['file']==NAME and final['origin']['allMainland']
    raw_source=(cases/SOURCE).read_bytes()
    assert hashlib.sha256(raw_source).hexdigest()==PIN
    source=b64(raw_source)
    replay=rpc(source,'replay',archive=archive,raw=json.dumps(receipt))
    assert replay['status']=='MATCH' and replay['sha256']==final['sha256']
    report=replay['report']
    assert report['text']==EDIT and report['boards']==100 and report['capUSD']==140000
    assert (report['sourcePrice'],report['targetPrice'])==(137100,129900)
    assert report['comparison']=='CIRCUIT_CHANGED' and report['verifiedSavings'] is None
    assert final['counts']['pins']==24 and final['counts']['nets']==7
    print('MATCH S54 | D return, E copy, edit record, 12 parts, 24 pins, 7 nets | release=false')
    native=folder/'native'
    required=('after.epro2','schematic.enet','pcb.enet')
    missing=[name for name in required if not (native/name).is_file()]
    if missing:
        print('PENDING native files: '+', '.join(missing))
        print('Recheck the final return directory after export. No native result yet.')
        return False
    verify_one(native,final['spec'])
    doc=m.c.docs(native/'after.epro2')
    assert normalized(doc)==normalized(m.compose(final['spec'])), 'native drift'
    pcb=m.c.bridge.pcb_of(doc)
    assert header40.inspect(doc,final['rows'],m.c.pin_map(pcb))==final['connectors']
    areas=dict(m.items(pcb,'POUR'))
    fills=m.items(pcb,'POURED')
    assert len(fills)==2 and {areas[json.loads(k)[1]]['layerId'] for k,v in fills
        if v['pourFill'] and areas[json.loads(k)[1]]['netName']=='GND'}=={1,2}
    print('MATCH S54 native structure | review DRC, diagrams and tabs separately')
    return True


if __name__=='__main__':
    if not __debug__: raise SystemExit('No -O')
    if not check(*map(Path,sys.argv[1:])):
        raise SystemExit(2)
