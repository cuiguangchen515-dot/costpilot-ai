"""Archive individual KiCad projects for isolated editor compatibility tests."""
from build import *
import zipfile,shutil,tempfile
def package(src,out):
    b=read(src/'routes.json')['board'];name='CP72_'+b['name']
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td);pcb=name+'.kicad_pcb';sheet=name+'.kicad_sch'
        for ext in ['kicad_pcb','kicad_pro','kicad_sch']:
            s=(src/('review.'+ext)).read_text().replace('"review.kicad_pro"','"'+name+'.kicad_pro"').replace('(project "review"',f'(project "{name}"')
            (dest/(name+'.'+ext)).write_text(s)
        for k in ['Stage7.kicad_sym','sym-lib-table','fp-lib-table']:shutil.copyfile(src/k,dest/k)
        shutil.copytree(src/'CostPilot.pretty',dest/'CostPilot.pretty')
        with zipfile.ZipFile(out/(name+'.zip'),'x',8) as z:
            for p in sorted(dest.rglob('*')):
                if p.is_file():z.write(p,p.relative_to(dest))
        for args in [['sch','export','netlist','--format','kicadxml','-o','nets.xml',sheet],['sch','erc','--format','json','--exit-code-violations','-o','erc.json',sheet],['pcb','drc','--refill-zones','--schematic-parity','--exit-code-violations','--format','json','-o','drc.json',pcb]]:
            subprocess.run(['kicad-cli']+args,check=True,cwd=dest)
        connectivity(dest/'nets.xml',b)
        print(name,sha(out/(name+'.zip')),'KICAD_ROUNDTRIP_OK',flush=True)
if __name__=='__main__':
    root,out=map(Path,sys.argv[1:]);out.mkdir()
    for q in specs:package(root/q['id'],out)
