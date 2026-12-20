"""Run with kicad-cli 10 on unpacked temporary copies only."""
from matrix import *
import tempfile,subprocess,xml.etree.ElementTree as ET
def run(base,out):
    verify(base)
    print(subprocess.check_output(['kicad-cli','version'],text=True))
    d=json.loads((base/'proof/LDO2/routes.json').read_bytes())
    want={ref:pad['net'] for ref,pad in d['pads'].items()}
    check(len(want)==12 and len(set(want.values()))==3,'PIN_REF')
    out.mkdir(parents=True)
    for case in TRIALS:
        target=out/case
        target.mkdir()
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(base/'projects'/(name(case)+'.zip')) as z:z.extractall(tmp)
            def cli(task,file,args):
                subprocess.run(['kicad-cli',*task.split(),*args,'-o',str((target/file).resolve()),name(case)+('.kicad_sch' if task.startswith('sch') else '.kicad_pcb')],cwd=tmp,check=True)
            cli('sch erc','erc.json',['--format','json'])
            erc=json.loads((target/'erc.json').read_bytes())
            check(erc['sheets'] and not any(s['violations'] for s in erc['sheets']),'ERC')
            cli('sch export netlist','pins.xml',['--format','kicadxml'])
            actual=[(n.get('ref')+'.'+n.get('pin'),net.get('name')) for net in ET.parse(target/'pins.xml').findall('./nets/net') for n in net.findall('node')]
            check(len(actual)==len(want) and dict(actual)==want,'NETS')
            for index in (1,2):
                args=['--format','json','--all-track-errors','--schematic-parity']
                if index==1:args+=['--refill-zones','--save-board']
                file='drc'+str(index)+'.json'
                cli('pcb drc',file,args)
                r=json.loads((target/file).read_bytes())
                check(all(r[k]==[] for k in ('violations','unconnected_items','schematic_parity')) and {'warning','error'}<=set(r['included_severities']),'DRC')
            board=Path(tmp,name(case)+'.kicad_pcb').read_text()
            original=files(base/'projects'/(name(case)+'.zip'))[name(case)+'.kicad_pcb'].decode()
            for expr in ('path','sheetname','sheetfile'):
                pat=r'\('+expr+r' "[^"]+"\)'
                check(Counter(re.findall(pat,board))==Counter(re.findall(pat,original)),'AFTER_SAVE '+expr)
            print(case,'ERC 0; both DRC, parity, unconnected 0; 12 exact pins; sheet links preserved')
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
