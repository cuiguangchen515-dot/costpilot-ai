"""S8.4 file audit. Python 3.10+, stdlib; optional independent KiCad 10 rerun."""
import sys,zipfile,tempfile,xml.etree.ElementTree as ET,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage56'))
from verify import check,one,parse_cu,gerber,read,sha
from collections import Counter
import json,math,csv,re
CASES=('LDO2','BUS4','BUS6','ADC4','ADC6','NODE4','NODE6')
def expected(b):
    return one((p['ref']+'.'+q['id'],q['net']) for p in b['parts'] for q in p['pads'])
def xml(path,want,prefix):
    root=ET.parse(path)
    actual=one((node.get('ref')+'.'+node.get('pin'),net.get('name')) for net in root.findall('./nets/net') for node in net.findall('node'))
    check(actual=={k:prefix+v for k,v in want.items()},'SCH_PINS')
def reports(p):
    for name in ['drc','again']:
        r=read(p/(name+'.json'))
        check(all(r[k]==[] for k in ['violations','unconnected_items','schematic_parity']) and {'warning','error'}<=set(r['included_severities']),'DRC_'+name)
    e=read(p/'erc.json')
    check(e['sheets'] and all(not s['violations'] for s in e['sheets']),'ERC')
def checkcase(p,*,ports=False):
    d=read(p/'routes.json');b=d['board'];layers=int(p.name[-1])
    check(d['layers']==layers and not d['release'] and p.name==b['name']+str(layers),'STACK')
    ps=d['pads'];want=expected(b);prefix='' if layers==2 or ports else '/'
    check({k:v['net'] for k,v in ps.items()}==want,'PAD_MAP')
    xml(p/'nets.xml',want,prefix);reports(p)
    sheet=(p/'review.kicad_sch').read_text()
    if ports and layers>2:
        names=re.findall(r'\(global_label "(\w+)" \(shape bidirectional\)',sheet)
        check(Counter(names)==Counter(want.values()) and len(names)==sheet.count('(global_label') and '(label "' not in sheet,'PORT_SET')
    else:check('(global_label' not in sheet,'GLOBAL_LABEL')
    check(not read(p/'review.kicad_pro')['board']['design_settings']['drc_exclusions'],'DRC_EXCLUSION')
    def tab(name):
        return one((r['Ref'],r) for r in csv.DictReader((p/name).read_text(encoding='utf-8-sig').splitlines()))
    bom=tab('BOM.csv');pos=tab('CPL.csv')
    check(set(bom)==set(pos)=={a['ref'] for a in b['parts']},'BOM_SET')
    for part in b['parts']:
        ref=part['ref'];loc=pos[ref];q=d['placement'][ref]
        check(part['mpn']==bom[ref]['Part']==loc['Val'] and part['footprint']==bom[ref]['Footprint']==loc['Package'],'MPN')
        check((float(loc['PosX']),float(loc['PosY']),float(loc['Rot'])%360)==(q['x'],q['y'],q['angle']),'POSE')
    cam=p/'cam';ls=['F']+['In'+str(i) for i in range(1,layers-1)]+['B']
    check({k.name for k in cam.glob('*_Cu.gbr')}=={'review-'+s+'_Cu.gbr' for s in ls},'GERBER_LAYERS')
    via=Counter((prefix+v['net'],tuple(v['at']),('C',.86,.86)) for v in d['vias'])
    stacks=[];total=0
    for layer in ls:
        data=gerber(cam/('review-'+layer+'_Cu.gbr'))
        pads,vs,tracks=parse_cu(data)
        check(Counter(vs)==via,'VIA_'+layer)
        if layer=='F':
            check(set(pads)==set(ps),'COPPER_SET')
            for k,(net,point,shape) in pads.items():
                r=ps[k]['rect']
                check(net==prefix+want[k] and tuple(ps[k]['center'])==point and shape==('R',round(r['x2']-r['x1'],6),round(r['y2']-r['y1'],6)),'PAD_'+k)
        else:check(not pads,'INNER_PAD')
        plane='VCC' if layer=={4:'In2',6:'In3'}.get(layers) else 'GND'
        if layers==6 and layer=='In2':
            check('G36*' not in data and tracks,'INNER_SIGNAL')
            plane=''
        else:check(re.findall(r'%TO.N,([^*]+)\*%\s*G36\*',data) and set(re.findall(r'%TO.N,([^*]+)\*%\s*G36\*',data))=={prefix+plane},'PLANE_'+layer)
        num={'F':0,'B':1}.get(layer,2 if layer=='In2' and layers==6 else -1)
        plan=Counter((prefix+t['net'],t['width'],tuple(sorted((tuple(a),tuple(b))))) for t in d['traces'] if t['layer']==num for a,b in zip(t['points'],t['points'][1:]))
        check(Counter(tracks)==plan,'TRACK_'+layer)
        total+=len(tracks);stacks.append(dict(layer=layer+'.Cu',tracks=len(tracks),plane=plane))
    drill=(cam/'review.drl').read_text()
    check('METRIC' in drill and re.findall(r'^T\d+C([\d.]+)',drill,re.M)==['0.520'] and drill.strip().endswith('M30'),'DRILL')
    check(Counter((float(u),float(v)) for u,v in re.findall(r'^X([\d.]+)Y([\d.]+)',drill,re.M))==Counter(tuple(round(x,3) for x in a['at']) for a in d['vias']),'DRILL_XY')
    ipc=one((ref+'.'+num,(net,(int(x)*.00254,int(y)*.00254))) for net,ref,num,x,y in re.findall(r'^327(\S+)\s+(\w+)\s*-(\d+)\s+A01X([+-]\d+)Y([+-]\d+)',(p/'nets.d356').read_text(),re.M))
    check(set(ipc)==set(ps) and all(n==prefix+want[k] and math.dist(pt,ps[k]['center'])<.002 for k,(n,pt) in ipc.items()),'IPC')
    return dict(name=p.name,parts=len(bom),layers=layers,stack=stacks,pins=len(ps),nets=len(set(want.values())),segments=total,vias=len(d['vias']),drc=0,erc=0,unconnected=0,parity=0,release=False,nativeDRC='NOT_RUN')
def verifyzip(proj,p,reopen,*,ports=False):
    stem=proj.stem
    with zipfile.ZipFile(proj) as z:
        check(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ZIP')
        for f in z.namelist():
            check('..' not in f and not f.startswith('/') and ':' not in f and '\\' not in f,'PATH')
            src=p/f.replace(stem,'review')
            raw=src.read_bytes()
            if f.startswith(stem+'.kicad_'):raw=rename(raw,stem)
            check(raw==z.read(f),'ZIP_DRIFT')
        check(all(stem+'.kicad_'+x in z.namelist() for x in ['sch','pcb','pro']),'MAIN_DOCS')
        if reopen:
            with tempfile.TemporaryDirectory() as folder:
                z.extractall(folder)
                def run(tool,*args):
                    subprocess.run(['kicad-cli',tool,*args,stem+'.kicad_'+tool],cwd=folder,check=True,timeout=120)
                run('sch','erc','--exit-code-violations','-o','erc.rpt')
                run('pcb','drc','--refill-zones','--all-track-errors','--schematic-parity','--exit-code-violations','-o','drc.rpt')
                run('sch','export','netlist','--format','kicadxml','-o','test.xml')
                xml(Path(folder)/'test.xml',expected(read(p/'routes.json')['board']),'' if p.name=='LDO2' or ports else '/')
def rename(raw,stem):
    return raw.replace(b'"review.kicad_pro"',('"'+stem+'.kicad_pro"').encode()).replace(b'(project "review"',('(project "'+stem+'"').encode())
def audit(root,reopen=False):
    rows=[]
    for n in CASES:
        p=root/'proof'/n
        r=checkcase(p)
        z=root/'projects'/('CP84_'+n+'.zip')
        verifyzip(z,p,reopen)
        r.update(sha256=sha(z),file=z.name);rows.append(r)
        print(n,r['pins'],r['layers'],r['segments'],'OK',flush=True)
    check(rows==read(root/'matrix.json'),'SUMMARY')
    print('MATCH 7 projects; KiCad rerun='+str(reopen)+'; web NOT_RUN; release=false')
if __name__=='__main__':audit(Path(sys.argv[1]),'--reopen' in sys.argv)
