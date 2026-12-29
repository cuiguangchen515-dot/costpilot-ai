"""Record deterministic API exchanges for the PCB component test."""
from pathlib import Path
import json, sys
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'brain'))
import intake, planning

q=planning.run(dict(design=json.loads((root/'demos/greenhouse.design.json').read_bytes()),
    history=['数量改为 200 套，增加蜂鸣器，切换到低成本方案',{'sku':'AHT20','fen':425}]))['plan']
steps=[]
def add(**kw):
    body=dict(op='pcb',saved=q,**kw)
    data=intake.handle(json.dumps(body).encode())
    steps.append([body,data])
    return data

r=add()
add(archive=r['archive'],expected=r['board']['sha256'])
add(archive='Zm9v',expected=r['board']['sha256'])
Path(sys.argv[2]).write_bytes(json.dumps(steps,ensure_ascii=False).encode())
