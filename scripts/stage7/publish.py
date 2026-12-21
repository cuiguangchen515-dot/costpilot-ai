"""Regenerate S7 snapshots only from validated output."""
from build import *
from audit7 import case,contract,pins,faults,run
def freeze(folder):
    save(folder/'manifest.json',{p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file() and p!=folder/'manifest.json'})
    return run(folder)
def snapshot(folder,n):
    p=folder/n;b=read(p/'routes.json');s=case(p);sim=read(p/'simulation.json')
    need(not sim['release'] and not sim['vendorModel'] and abs(sim['measured']/sim['expected']-1)<.005,'MODEL')
    return dict(board=b['board'],pads=b['pads'],vias=b['vias'],traces=b['traces'],positions=b['placement'],labels=b['labels'],
        checks=s,simulation=sim,pinMap=pins(n),fault=faults[n],hashes={k:sha(p/k) for k in ['review.kicad_pcb','review.kicad_sch','nets.xml','BOM.csv','CPL.csv','reopen.json']})
if __name__=='__main__':
    folders=[Path(v) for v in sys.argv[1:]]
    need(len(folders)==2,'TWO_FOLDERS')
    for folder in folders:print(json.dumps(freeze(folder),ensure_ascii=False))
    data=[[snapshot(f,n) for f in folders] for n in contract]
    (HERE.parents[1]/'frontend/src/pcb/s7.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
