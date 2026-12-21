"""Rebuild from pinned KiCad inputs. No JLC identifiers are written."""
import hashlib, json, re, sys, subprocess, tempfile, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'stage56'))
from board import kicad

FAMILIES=('LDO','RC','LED','TIMER','AMP','MCU')
VARIANTS=('U','V','N')
def need(ok,label):
    if not ok:
        raise ValueError(label)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def build_one(folder,case,v,out):
    with zipfile.ZipFile(folder/(case+'.zip')) as z:
        data={n:z.read(n) for n in z.namelist()}
    a,=[n[:-10] for n in data if n.endswith('.kicad_pcb')]
    stem='CP814_'+case+'_'+v+'_'+sha(folder/(case+'.zip'))[:6]
    data={n.replace(a,stem):buf.replace(a.encode(),stem.encode()) for n,buf in data.items()}
    sch=data[stem+'.kicad_sch'].decode()
    root=re.search(r'\(uuid ([0-9a-f-]{36})\)',sch)[1]
    ids=re.findall(r'\(symbol \(lib_id "Stage7:[^"]+"\)[^\n]*?\(uuid ([0-9a-f-]{36})\)\s+\(property "Reference" "(\w+)"',sch)
    refmap={ref:uid for uid,ref in ids}
    plan=json.loads((folder/(case+'.json')).read_bytes())
    parts={x['ref']:x for x in plan['board']['parts']}
    need(set(parts)==set(refmap) and len(ids)==len(set(refmap.values()))==len(parts),'SCHEMATIC_IDS')
    key=stem+'.kicad_pcb'
    initial=data[key].decode()
    orig={r:i for i,r in re.findall(r'\n\t\t\(uuid "([^"]+)"\)\s+\(at [^)]+\)\s+\(property "Reference" "(\w+)"',initial)}
    need(set(orig)==set(parts) and not set(orig.values())&set(refmap.values()),'PCB_IDS')
    text=initial if v=='U' else kicad(plan)
    for r,uid in refmap.items():
        path=f'(path "/{root}/{uid}")\n\t\t(sheetname "/")\n\t\t(sheetfile "{stem}.kicad_sch")'
        if v=='U':
            need(text.count(orig[r])==1,'MULTI_UUID')
            text=text.replace(orig[r],uid)
            if case!='LDO':
                need(text.count(f'(path "/{uid}")')==1,'SOURCE_PATH')
                text=text.replace(f'(path "/{uid}")',path)
        else:
            p=parts[r]
            fields=[('Name','Stage7_LDO_'+r if case=='LDO' else p['mpn']),('Nominal',p['value']),('Supplier',p['supplier'])]
            extra=''.join(f'(property "{k}" "{val}" (at 0 0 0) (layer "F.Fab") hide (effects (font (size 0.8 0.8) (thickness 0.14))))' for k,val in fields)
            marker='(attr smd)\n(fp_text reference "'+r+'"'
            need(text.count(marker)==1,'LABEL')
            fp=uid if v=='V' else orig[r]
            text=text.replace(marker,f'(uuid "{fp}") '+path+' '+extra+marker)
        need(text.count(path)==1,'PATH')
    if v=='U' and case=='LDO':
        check=text
        for r,uid in refmap.items():
            check=check.replace('(uuid "'+uid+'")','(uuid "'+orig[r]+'")')
        need(check==initial,'NON_UUID_CHANGE')
    need('Channel ID' not in text+sch and '$1ie' not in text+sch,'JLC_OVERRIDE')
    data[key]=text.encode()
    dest=out/(stem+'.zip')
    with zipfile.ZipFile(dest,'x') as z:
        for n,b in sorted(data.items()):
            z.writestr(zipfile.ZipInfo(n,(2026,12,20,0,0,0)),b,compress_type=8)
    return dest,plan,refmap,orig

def validate(path,plan,refmap,orig,v,log):
    name=path.stem
    log.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(path) as z:
            z.extractall(tmp)
        def cli(task,target,*args):
            file=name+('.kicad_sch' if task.startswith('sch') else '.kicad_pcb')
            output=(log/target).resolve()
            subprocess.run(['kicad-cli',*task.split(),*args,'-o',str(output),file],cwd=tmp,check=True,
                           stdout=subprocess.DEVNULL,timeout=90)
            return output
        erc=json.loads(cli('sch erc','erc.json','--format','json').read_bytes())
        need(erc['sheets'] and all(s['violations']==[] for s in erc['sheets']),'ERC')
        xml=ET.parse(cli('sch export netlist','nets.xml','--format','kicadxml'))
        want={k:v['net'] for k,v in plan['pads'].items()}
        pins=[(n.get('ref')+'.'+n.get('pin'),net.get('name')) for net in xml.findall('./nets/net') for n in net.findall('node')]
        need(len(pins)==len(want) and dict(pins)==want,'PINS')
        for i in (1,2):
            opts=['--refill-zones','--save-board'] if i==1 else []
            result=cli('pcb drc',f'drc{i}.json','--format','json','--all-track-errors','--schematic-parity',*opts)
            drc=json.loads(result.read_bytes())
            need(all(drc[k]==[] for k in ('violations','unconnected_items','schematic_parity')) and
                {'warning','error'}<=set(drc['included_severities']),'DRC')
        txt=Path(tmp,name+'.kicad_pcb').read_text()
        rows=txt.split('\n\t(footprint "')[1:]
        need(len(rows)==len(refmap),'FOOTPRINTS')
        seen=set()
        for row in rows:
            r=re.search(r'\(property "Reference" "([^"]+)"',row)[1]
            aid=re.search(r'\(uuid "([^"]+)"',row)[1]
            need(r not in seen and aid==(orig if v=='N' else refmap)[r],'FP_UUID '+r)
            need(re.search(r'\(path "/[a-f0-9-]{36}/'+refmap[r]+r'"\)',row) and
                 '(sheetname "/")' in row and f'(sheetfile "{name}.kicad_sch")' in row,'LINKS')
            seen.add(r)
        # Compare saved copper primitives across the three input encodings.
        def section(kind):
            return re.findall(r'^\t\('+kind+r'\n.*?^\t\)$',txt,re.M|re.S)
        seg=section('segment')
        vias=section('via')
        zones=section('zone')
        need(len(seg)==sum(len(t['points'])-1 for t in plan['traces']) and len(vias)==len(plan['vias']) and len(zones)==2,'COUNTS')
        metal=sorted(re.sub(r'\s*\(uuid "[^"]+"\)','',s) for s in seg+vias+zones+section('gr_rect'))
        return dict(sha256=sha(path),pins=len(want),parts=len(refmap),nets=len(set(want.values())),
                    segments=len(seg),vias=len(vias),copper=hashlib.sha256(json.dumps(metal).encode()).hexdigest(),
                    erc=0,drc=[0,0],unconnected=[0,0],parity=[0,0],jlc='NOT_RUN',release=False)

def main(folder,out):
    version=subprocess.check_output(['kicad-cli','version'],text=True).strip()
    need(version.startswith('10.'),'KICAD_VERSION')
    for line in (HERE/'inputs.sha256').read_text().splitlines():
        h,n=line.split('  ')
        need(sha(folder/n)==h,'BASE '+n)
    out.mkdir()
    report={}
    for case in FAMILIES:
        results={}
        for v in VARIANTS:
            dest,d,ids,old=build_one(folder,case,v,out)
            results[v]=dict(file=dest.name,**validate(dest,d,ids,old,v,out/dest.stem))
            print(case,v,results[v]['pins'],results[v]['copper'][:12],flush=True)
        need(len(set(z['copper'] for z in results.values()))==1,'COPPER '+case)
        report[case]=results
    (out/'results.json').write_text(json.dumps(dict(kiCad=version,cases=report,release=False),indent=2))
if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
