import csv,xml.etree.ElementTree as ET,subprocess
from generate import *
sys.path.insert(0,str(HERE.parent/'stage56'))
from board import kicad,route,rect,sr,segments
from library import write_lib
from verify import cross,sha
from schematic import sch,uid

def silk(d):
    b=d['board'];boxes={}
    for p in b['parts']:
        t=d['placement'][p['ref']];w,h=p['w'],p['h']
        if t['angle']%180:w,h=h,w
        boxes[p['ref']]=(t['x'],t['y'],w,h)
    taken=list(boxes.values());out={}
    for ref,(x,y,w,h) in boxes.items():
        tw,th=.86*len(ref)+.26,1.1
        options=[]
        for extra in [0,.4,.8,1.2,1.6,2,2.4]:
            dx=(w+tw)/2+.28+extra;dy=(h+th)/2+.28+extra
            for offset in (0,.5,-.5,1,-1,1.5,-1.5,2,-2,3,-3):
                for i,(u,v) in enumerate([(x+offset,y+dy),(x+offset,y-dy),(x-dx,y+offset),(x+dx,y+offset)]):
                    if min(u-tw/2,b['width']-u-tw/2,v-th/2,b['height']-v-th/2)<.32:continue
                    if any(abs(u-a)<(tw+l)/2+.1 and abs(v-c)<(th+k)/2+.1 for a,c,l,k in taken):continue
                    box=rect(u,v,tw,th)
                    if any(sr((*via['at'],*via['at']),box)<d['viaSize']/2+.18 for via in d['vias']):continue
                    over=any(sr(s,box)<t['width']/2+.05 for t in d['traces'] if t['layer']==0 for s in segments(t['points']))
                    options.append((extra+abs(offset)*.7+i*.09+over*1.35,round(u,6),round(v,6)))
        need(options,'SILK_SPACE '+ref)
        _,u,v=min(options);taken.append((u,v,tw,th));out[ref]=(u,v)
    return out

def write(r,path):
    b=r['handoff']['input'];n=b['name']
    need(b==generate(b['request']),'INPUT_MISMATCH')
    return emit(r,path)

def emit(r,path):
    # Caller has checked the complete generated request against the stage recipe.
    b=r['handoff']['input'];n=b['name']
    d=route(r);d['labels']=silk(d);path.mkdir(parents=True,exist_ok=False)
    save(path/'routes.json',d)
    sch(b,path);write_lib(path,d)
    text=kicad(d)
    for p in b['parts']:
        ref=p['ref'];k='(attr smd)\n(fp_text reference "'+ref+'"'
        need(text.count(k)==1,'FP_LINK')
        attrs=''.join(f'(property "{field}" "{p[col]}" (at 0 0 0) (layer "F.Fab") hide (effects (font (size 0.8 0.8) (thickness 0.14))))' for field,col in [('Name','mpn'),('Nominal','value'),('Supplier','supplier')])
        marker=k.replace('(attr smd)','(attr smd dnp)') if p.get('dnp') else k
        text=text.replace(k,f'(path "/{uid(n+"_"+ref)}") '+attrs+marker)
    (path/'review.kicad_pcb').write_text(text)
    with (path/'BOM.csv').open('w',newline='',encoding='utf-8-sig') as f:
        wr=csv.writer(f);wr.writerow(['Ref','MPN','Supplier','Footprint','Qty','Value'])
        for p in b['parts']:wr.writerow([p['ref'],p['mpn'],p['supplier'],p['footprint'],1,p['value']])
    return b

def cli(folder,tool,*args):
    subprocess.run(['kicad-cli',tool,*args,'review.kicad_'+tool],cwd=folder,check=True,timeout=120)
def connectivity(xml,b):
    root=ET.parse(xml)
    a={}
    for net in root.findall('./nets/net'):
        for node in net.findall('node'):
            key=node.attrib['ref']+'.'+node.attrib['pin']
            need(key not in a,'DUPLICATE_NODE')
            a[key]=net.attrib['name']
    expect={p['ref']+'.'+t['id']:t['net'] for p in b['parts'] for t in p['pads']}
    need(a==expect,'SCH_NETLIST '+str(set(a.items())^set(expect.items()))[:250])
    return a

def run(folder,b):
    for phase,args in [('drc',['--refill-zones','--save-board']),('reopen',['--all-track-errors'])]:
        cli(folder,'pcb','drc',*args,'--schematic-parity','--format','json','-o',phase+'.json')
    cli(folder,'sch','erc','--format','json','-o','erc.json')
    cli(folder,'sch','export','netlist','--format','kicadxml','-o','nets.xml')
    cli(folder,'sch','export','pdf','-o','schematic.pdf')
    connectivity(folder/'nets.xml',b)
    for name in ['drc','reopen']:
        z=read(folder/(name+'.json'))
        need(not z['violations'] and not z['unconnected_items'] and z.get('schematic_parity')==[],'DRC '+name)
    need(all(not s['violations'] for s in read(folder/'erc.json')['sheets']),'ERC')
    cli(folder,'pcb','export','gerbers','--no-protel-ext','--use-drill-file-origin','-o','cam/','-l','F.Cu,B.Cu,F.Paste,F.Mask,B.Mask,F.Silkscreen,Edge.Cuts')
    cli(folder,'pcb','export','drill','--drill-origin','plot','-o','cam/')
    cli(folder,'pcb','export','pos','--format','csv','--units','mm','--use-drill-file-origin','--side','front','-o','CPL.csv')
    cli(folder,'pcb','export','ipcd356','-o','nets.d356')
    (folder/'review.kicad_prl').unlink(missing_ok=True)
    return cross(folder,b)

if __name__=='__main__':
    root=Path(sys.argv[2]).resolve()
    for p in sorted(Path(sys.argv[1]).glob('*.json')):
        if len(sys.argv)>3 and p.stem not in sys.argv[3:]:continue
        target=root/p.stem
        b=write(read(p),target)
        print(run(target,b),flush=True)
