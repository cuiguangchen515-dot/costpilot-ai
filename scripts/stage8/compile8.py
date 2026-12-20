"""Compile KiCad review projects. Keep all-pad audit data separate from fitted BOM."""
from variants import *
import csv,zipfile,shutil,os,io,xml.etree.ElementTree as ET
from build import emit,run,sha,connectivity
from sim import simulate
from concurrent.futures import ProcessPoolExecutor
def one(args):
    tier,n,plan,out=args
    folder=out/tier/n
    r=read(plan/tier/(n+'.json'))
    need(r['handoff']['input']==variant(n,tier),'PLAN_DRIFT')
    b=emit(r,folder)
    data=run(folder,b)
    simulate(b,folder)
    dnp=sorted(p['ref'] for p in b['parts'] if p.get('dnp'))
    root=ET.parse(folder/'nets.xml')
    flags=sorted(c.get('ref') for c in root.findall('./components/comp') if any(a.get('name')=='dnp' for a in c.findall('property')))
    need(flags==dnp,'DNP_XML '+str(flags))
    for src,dest in [('BOM.csv','Fitted_BOM.csv'),('CPL.csv','Fitted_CPL.csv')]:
        with (folder/src).open(encoding='utf-8-sig') as inp,(folder/dest).open('w',newline='',encoding='utf-8-sig') as o:
            reader=csv.DictReader(inp);writer=csv.DictWriter(o,fieldnames=reader.fieldnames)
            writer.writeheader();writer.writerows(row for row in reader if row['Ref'] not in dnp)
    name='CP8_'+n+'_'+tier
    with zipfile.ZipFile(out/'projects'/(name+'.zip'),'x',8) as z:
        for file in sorted(folder.rglob('*')):
            if not file.is_file():continue
            rel=file.relative_to(folder).as_posix()
            if file.name in ('review.kicad_pro','review.kicad_sch','review.kicad_pcb'):
                s=file.read_text().replace('"review.kicad_pro"','"'+name+'.kicad_pro"').replace('(project "review"',f'(project "{name}"')
                z.writestr(rel.replace('review.',name+'.'),s)
            elif rel.startswith('CostPilot.pretty/') or rel in ('Stage7.kicad_sym','sym-lib-table','fp-lib-table','Fitted_BOM.csv','Fitted_CPL.csv','schematic.pdf','simulation.json'):z.write(file,rel)
        z.writestr('REVIEW.txt',f'Stage 8 / {n} / {tier}\nDo not populate: {", ".join(dnp) or "none"}.\nEngineering review only; no fabrication. Review pads, paste apertures and assembly separately. No ESD compliance claim.\n')
    print('DONE',n,tier,data,flush=True)
def build(plan,out,only):
    (out/'projects').mkdir(parents=True,exist_ok=True)
    jobs=[(t,n,plan,out) for t in tiers for n in contract if not only or t+'-'+n in only]
    with ProcessPoolExecutor(max_workers=2) as ex:
        futures=[ex.submit(one,a) for a in jobs];fails=[]
        for a,f in zip(jobs,futures):
            try:f.result()
            except Exception as e:print('FAILED',a[:2],repr(e),flush=True);fails.append(a[:2])
    need(not fails,'FAILED '+str(fails))
if __name__=='__main__':build(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3:])
