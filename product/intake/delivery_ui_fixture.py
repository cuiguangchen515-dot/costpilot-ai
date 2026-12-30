"""Record deterministic API exchanges for the delivery component test."""
from pathlib import Path
import json, sys
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'brain'))
import intake, planning

q=planning.run(dict(design=json.loads((root/'demos/greenhouse.design.json').read_bytes()),
    history=['数量改为 200 套，增加蜂鸣器，切换到低成本方案',{'sku':'AHT20','fen':425}]))['plan']
previous=planning.run(dict(design=q['design'],history=[]))['plan']
steps=[]
def add(**kw):
    body=dict(op='delivery',saved=q,previous=previous,**kw)
    data=intake.handle(json.dumps(body).encode())
    assert data['status']=='OK',data.get('reason')
    steps.append([body,data])
    return data

r=add()
add(verify=r['archive'])
Path(sys.argv[2]).write_bytes(json.dumps(steps,ensure_ascii=False).encode())
