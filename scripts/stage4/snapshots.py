"""Package verified examples for the offline workbench. Never relabel a modified board."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage56'))
from verify import verify,read,sha,check
plans,cam=map(Path,sys.argv[1:])
out=[]
for report in verify(cam):
    name=report['name'];folder=cam/name
    d=read(folder/'routes.json')
    pl=read(plans/(name.split('-')[0]+'.json'))
    check(pl['handoff']['placement']==d['placement'] and pl['handoff']['input']==d['board'],'STALE_PLAN')
    out.append(dict(stats=report,plan=pl,traces=d['traces'],vias=d['vias'],labels=d['labels'],
                    hashes={f:sha(folder/f) for f in ['review.kicad_pcb','routes.json','reopen.json','BOM.csv','CPL.csv']}))
(Path(__file__).resolve().parents[2]/'frontend/src/pcb/verified.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
