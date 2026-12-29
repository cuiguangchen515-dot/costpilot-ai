"""Create sample UI fixtures without starting any server or browser."""
from pathlib import Path
import sys
import json

def isolate(event,args):
    if event.startswith(('socket.','subprocess.','os.system','os.startfile')):
        raise RuntimeError('offline only')

sys.addaudithook(isolate)
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/'brain'))
import studio

def post(request,reopen=False):
    return (studio.handle_reopen if reopen else studio.handle)(json.dumps(request).encode())

sample=post(dict(op='mix33',sample='FFL'))
source=sample['project']
plan=post(dict(op='mix33',text='把CH1改成两级低通',before=source['spec'],consent=False,provider='local'))
issued=post(dict(op='mix33',ticket=plan['ticket']))
target=issued['project']
before=post(dict(op='review36',archive=source['archive'],previous=None,count=100,book=None),True)
after=post(dict(op='review36',archive=target['archive'],previous=source['archive'],count=100,book=None),True)
Path(sys.argv[2]).write_bytes(json.dumps(dict(sample=sample,plan=plan,issued=issued,before=before,after=after)).encode())
