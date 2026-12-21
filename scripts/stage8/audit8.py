"""Audit files and assembled parts. Optional KiCad re-open test on the exact archives."""
from variants import *
import base64,hashlib,zipfile,tempfile,csv,io,xml.etree.ElementTree as ET
from verify import cross,sha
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


def fitted(b):
    return {p['ref']:p for p in b['parts'] if not p.get('dnp')}
def table(raw):
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    need(len(rows)==len({r['Ref'] for r in rows}),'DUPLICATE_BOM')
    return {r['Ref']:r for r in rows}
def validate_table(b,raw,cpl):
    expected=fitted(b);actual=table(raw);pick=table(cpl)
    need(set(actual)==set(expected)==set(pick),'ASSEMBLY_SET')
    for ref,p in expected.items():
        a=actual[ref]
        need([a['MPN'],a['Supplier'],a['Footprint'],a['Value'],a['Qty']]==[p['mpn'],p['supplier'],p['footprint'],p['value'],'1'] and pick[ref]['Val']==p['mpn'],'ASSEMBLY_PART')
def check_xml(p,b):
    connectivity(p,b)
    root=ET.parse(p)
    flags=sorted(c.get('ref') for c in root.findall('./components/comp') if any(a.get('name')=='dnp' for a in c.findall('property')))
    need(flags==sorted(p['ref'] for p in b['parts'] if p.get('dnp')),'DNP')
    need({c.get('ref'):c.findtext('value') for c in root.findall('./components/comp')}=={p['ref']:p['mpn'] for p in b['parts']},'VALUES')
def check(root,n,tier,reopen=False):
    path=root/tier/n;b=variant(n,tier);d=read(path/'routes.json');verify(d['board'],n,tier)
    stats=cross(path,b)
    for k in ('drc','reopen'):need(read(path/(k+'.json'))['schematic_parity']==[],'PARITY')
    erc=read(path/'erc.json')
    need(erc['sheets'] and all(not r['violations'] for r in erc['sheets']),'ERC')
    check_xml(path/'nets.xml',b)
    sim=read(path/'simulation.json')
    need(sim['vendorModel'] is False and not sim['release'] and abs(sim['measured']/sim['expected']-1)<.005,'SPICE')
    proj='CP8_'+n+'_'+tier;z=root/'projects'/(proj+'.zip')
    with zipfile.ZipFile(z) as arc:
        names=arc.namelist();need(len(names)==len(set(names)) and arc.testzip() is None,'ARCHIVE')
        validate_table(b,arc.read('Fitted_BOM.csv'),arc.read('Fitted_CPL.csv'))
        for f in ['Fitted_BOM.csv','Fitted_CPL.csv','schematic.pdf','simulation.json','Stage7.kicad_sym','sym-lib-table','fp-lib-table']+['CostPilot.pretty/'+p['footprint']+'.kicad_mod' for p in b['parts']]:
            need(arc.read(f)==(path/f).read_bytes(),'ZIP_RECORD')
        for suffix in ['kicad_sch','kicad_pcb','kicad_pro']:
            s=(path/('review.'+suffix)).read_text().replace('"review.kicad_pro"','"'+proj+'.kicad_pro"').replace('(project "review"',f'(project "{proj}"')
            need(arc.read(proj+'.'+suffix)==s.encode(),'ZIP_PROJECT')
        if reopen:
            with tempfile.TemporaryDirectory() as td:
                q=Path(td)
                need(all((q/f).resolve().is_relative_to(q) for f in names),'ZIP_PATH')
                arc.extractall(q)
                cli=lambda *cmd:subprocess.run(['kicad-cli',*cmd],cwd=q,check=True,timeout=90)
                cli('sch','erc','--exit-code-violations','--format','json','-o','erc.json',proj+'.kicad_sch')
                cli('sch','export','netlist','--format','kicadxml','-o','test.xml',proj+'.kicad_sch')
                cli('pcb','drc','--refill-zones','--schematic-parity','--exit-code-violations','--format','json','-o','checked.json',proj+'.kicad_pcb')
                check_xml(q/'test.xml',b)
                need(all(read(q/'checked.json')[k]==[] for k in ('violations','unconnected_items','schematic_parity')),'ARCHIVE_DRC')
    return dict(case=n,tier=tier,board=b,pads=d['pads'],traces=d['traces'],vias=d['vias'],positions=d['placement'],labels=d['labels'],stats=stats,simulation=sim,sha=sha(z),file=z.name,assembly=len(fitted(b)),erc=0,parity=0,release=False)
def publish(root,ui,reopen):
    cases=[];bundles={}
    for n in contract:
        for t in tiers:
            c=check(root,n,t,reopen);cases.append(c)
            bundles[c['file']]=base64.b64encode((root/'projects'/c['file']).read_bytes()).decode()
            print(n,t,c['assembly'],c['stats']['pins'],c['sha'],flush=True)
    obj={p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob('*')) if p.is_file() and p!=root/'manifest.json'}
    if ui:
        save(root/'manifest.json',obj)
        for name,data in [('cases',cases),('bundles',bundles)]:
            (ui/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    else:need(read(root/'manifest.json')==obj,'DIGEST')
    print('PASS 18 variants, 6 circuits; reopen='+str(reopen)+'; release=false')
if __name__=='__main__':
    root=Path(sys.argv[1]);ui=Path(sys.argv[sys.argv.index('--publish')+1]) if '--publish' in sys.argv else None
    publish(root,ui,'--reopen' in sys.argv)
