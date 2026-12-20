"""One independent KiCad root-sheet label experiment. Never an acceptance substitute."""
from pathlib import Path
import sys,json,zipfile,tempfile,subprocess,xml.etree.ElementTree as ET,re
from audit7 import pins
from verify import sha,check
def probe(source,target):
    with tempfile.TemporaryDirectory() as td:
        path=Path(td);old='CP72_RC';new='CP72_RC_LOCAL'
        with zipfile.ZipFile(source) as z:
            for name in z.namelist():
                f=path/name.replace(old+'.',new+'.')
                check(f.resolve().is_relative_to(path),'MEMBER')
                if name.endswith('/'):continue
                f.parent.mkdir(exist_ok=True,parents=True)
                s=z.read(name).decode()
                if name.endswith('.kicad_sch'):
                    s=s.replace('(project "'+old+'"','(project "'+new+'"')
                    s,count=re.subn(r'\(global_label "(IN|GND|OUT)" \(shape passive\)',r'(label "\1"',s)
                    check(count==8 and 'global_label' not in s,'LABEL_COUNT')
                if name.endswith('.kicad_pcb'):
                    s=re.sub(r'\(net "(IN|OUT|GND)"\)',r'(net "/\1")',s)
                if name.endswith('.kicad_pro'):s=s.replace(old+'.kicad_pro',new+'.kicad_pro')
                f.write_text(s)
        files=[f for f in path.rglob('*') if f.is_file()]
        def cli(*args):subprocess.run(['kicad-cli',*args],check=True,cwd=path)
        cli('sch','erc','--format','json','--exit-code-violations','-o','erc.json',new+'.kicad_sch')
        cli('sch','export','netlist','--format','kicadxml','-o','nets.xml',new+'.kicad_sch')
        cli('pcb','drc','--schematic-parity','--refill-zones','--exit-code-violations','--format','json','-o','drc.json',new+'.kicad_pcb')
        d=json.loads((path/'drc.json').read_bytes())
        check(all(d[k]==[] for k in ('violations','unconnected_items','schematic_parity')),'DRC')
        got=[(p.get('ref')+'.'+p.get('pin'),net.get('name')) for net in ET.parse(path/'nets.xml').findall('./nets/net') for p in net.findall('node')]
        check(sorted(got)==sorted((k,'/'+v) for k,v in pins('RC').items()),'LOCAL_PATHS')
        with zipfile.ZipFile(target,'x',8) as z:
            for f in files:z.write(f,f.relative_to(path))
        print(sha(target),sorted(got),'PROBE_ONLY')
if __name__=='__main__':probe(Path(sys.argv[1]),Path(sys.argv[2]))
