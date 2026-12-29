"""Prepare component test responses offline with the unpacked app."""
import json, sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'brain'))
import intake

def result(**kw):
    return intake.handle(json.dumps(dict(op='plan',**kw)).encode())

a,b=[json.loads((root/'demos'/(k+'.design.json')).read_bytes()) for k in ('greenhouse','robot')]
c='数量改为 200 套，增加蜂鸣器，切换到低成本方案'
items=[]
def step(**kw):
    res=result(**kw)
    items.append([dict(op='plan',**kw),res])
    return res.get('plan')
step(design=a)
step(saved=result(design=a,history=[c])['plan'])
step(design=a)
p=step(design=a,history=[],edit=c)
step(design=a,history=[c],edit='SDA 改到 GPIO5')
step(design=a,history=[c])
step(design=a,history=[c],edit='无法解析的操作')
step(saved=p)
step(design=b)
step(design=b,history=[],edit='高可靠性优先')
f=root/'water/01_水质需求.md'
w=intake.confirm(dict(name='水质监测板',note='',docs=[intake.extract(f.name,f.read_bytes())],answers={},ack=True))
step(design=w)
step(saved=result(design=a)['plan'])
step(saved=result(design=a,history=[c,dict(sku='AHT20',fen=425)])['plan'])
Path(sys.argv[2]).write_bytes(json.dumps(items,ensure_ascii=False).encode())
