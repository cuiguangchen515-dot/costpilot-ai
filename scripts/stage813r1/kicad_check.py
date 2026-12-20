"""Two local passes in a new scratch directory. Never save into the delivery ZIP."""
from build import project,NAME,sha
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
import xml.etree.ElementTree as ET
import subprocess,json,sys,re,zipfile

def run(folder,out):
    out.mkdir()
    target=project(folder)
    print('input',sha(target),'KiCad',subprocess.check_output(['kicad-cli','version'],text=True).strip())
    ref=json.loads((folder/'proof/LDO2/routes.json').read_bytes())
    want={k:v['net'] for k,v in ref['pads'].items()}
    with TemporaryDirectory() as tmp:
        with zipfile.ZipFile(target) as z:z.extractall(tmp)
        pcb=Path(tmp)/(NAME+'.kicad_pcb')
        initial=pcb.read_text()
        def cmd(args,file,*options):
            filename=NAME+('.kicad_pcb' if args.startswith('pcb') else '.kicad_sch')
            subprocess.run(['kicad-cli',*args.split(),*options,'-o',str((out/file).resolve()),filename],cwd=tmp,check=True)
        cmd('sch erc','erc.json','--format','json')
        rows=json.loads((out/'erc.json').read_bytes())['sheets']
        if not rows or any(r['violations'] for r in rows):raise ValueError('ERC')
        cmd('sch export netlist','pins.xml','--format','kicadxml')
        pins=[(p.get('ref')+'.'+p.get('pin'),net.get('name')) for net in ET.parse(out/'pins.xml').findall('./nets/net') for p in net.findall('node')]
        if len(pins)!=12 or dict(pins)!=want:raise ValueError('NETLIST')
        for i in (1,2):
            file='drc%d.json'%i
            cmd('pcb drc',file,'--all-track-errors','--schematic-parity','--format','json',
                *(['--refill-zones','--save-board'] if i==1 else []))
            report=json.loads((out/file).read_bytes())
            if any(report[f] for f in ('violations','unconnected_items','schematic_parity')) or not {'warning','error'}<=set(report['included_severities']):
                raise ValueError(file)
        links=r'\((path|sheetname|sheetfile) "([^"]+)"\)'
        if Counter(re.findall(links,initial))!=Counter(re.findall(links,pcb.read_text())):raise ValueError('PATHS')
    print('ERC 0, 12/12 pins, DRC 0+0, unconnected and parity 0. JLC native NOT_RUN. release=false')
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
