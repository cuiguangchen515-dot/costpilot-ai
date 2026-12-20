from design import *
import csv,shutil,re,zipfile,hashlib
from build import cli
import xml.etree.ElementTree as ET

def emit(d,p):
    b=d['board'];name=b['name'];p.mkdir(parents=True,exist_ok=False)
    d['supply']='VCC'
    b['sheet']=design(name)[0]['sheet']
    save(p/'routes.json',d)
    write_lib(p,d);sch(b,p)
    text=kicad(d)
    text=re.sub(r'(\(net(?: \d+|_name) ")',r'\1/',text)
    for part in b['parts']:
        ref=part['ref'];key='(attr smd)\n(fp_text reference "'+ref+'"'
        need(text.count(key)==1,'FP_LINK')
        fields=''.join(f'(property "{field}" "{v}" (at 0 0 0) (layer "F.Fab") hide (effects (font (size 0.8 0.8) (thickness 0.14))))' for field,v in [('Name','Stage7_'+name+'_'+ref),('Nominal',part['value']),('Supplier',part['supplier'])])
        text=text.replace(key,f'(path "/{uid(name+"_"+ref)}") '+fields+key)
    (p/'review.kicad_pcb').write_text(text)
    with (p/'BOM.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['Ref','Value','Part','Footprint','Binding'])
        for a in b['parts']:w.writerow([a['ref'],a['value'],a['mpn'],a['footprint'],a['supplier']])
def run(p):
    cli(p,'pcb','drc','--refill-zones','--save-board','--schematic-parity','--all-track-errors','--format','json','-o','drc.json')
    cli(p,'sch','erc','--format','json','-o','erc.json')
    cli(p,'sch','export','netlist','--format','kicadxml','-o','nets.xml')
    cli(p,'sch','export','pdf','-o','schematic.pdf')
    cli(p,'pcb','drc','--schematic-parity','--all-track-errors','--format','json','-o','again.json')
if __name__=='__main__':
    f=Path(sys.argv[1]);p=Path(sys.argv[2])/f.stem
    emit(read(f),p);run(p)
def cam(p):
    n=read(p/'routes.json')['layers']
    layers=['F.Cu']+['In%d.Cu'%i for i in range(1,n-1)]+['B.Cu','F.Paste','F.Mask','B.Mask','F.Silkscreen','Edge.Cuts']
    cli(p,'pcb','export','gerbers','--no-protel-ext','--use-drill-file-origin','-o','cam/','-l',','.join(layers))
    cli(p,'pcb','export','drill','--drill-origin','plot','-o','cam/')
    cli(p,'pcb','export','pos','--format','csv','--units','mm','--use-drill-file-origin','--side','front','-o','CPL.csv')
    cli(p,'pcb','export','ipcd356','-o','nets.d356')
    (p/'review.kicad_prl').unlink(missing_ok=True)
