"""Local check of the return tree before packaging. It never writes evidence or executes return files."""
from pathlib import Path
from hashlib import sha256
import json,sys,zipfile
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'brain')]
import mixed31 as m
from accept33 import CASES
from providers import strict


def verify_one(folder,spec):
    name=m.title(spec)
    expected=m.contract(spec)[0]
    path=folder/'after.epro2'
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist())>24000000:raise ValueError('size limit')
        if [x for x in z.namelist() if x.endswith('.epru')]!=[name+'.epru']:raise ValueError('wrong EPRU')
        if strict(z.read('project2.json'))['title']!=name:raise ValueError('title mismatch')
    doc=m.c.docs(path)
    pc=m.c.bridge.pcb_of(doc)
    if m.c.pin_map(pc)!=expected:raise ValueError('exported pad nets differ')
    baseline=m.compose(spec)
    target=m.c.attrs(m.c.bridge.pcb_of(baseline))
    projects=set()
    for side in ('schematic','pcb'):
        obj=strict((folder/(side+'.enet')).read_bytes())
        projects.add(obj['projectId'])
        pins={}
        if len(obj['components'])!=len(target):raise ValueError(side+' component count')
        for uid,row in obj['components'].items():
            a=row['props']
            ref=a['Designator']
            cmp,f=target[ref]
            if uid!=a['Unique ID'] or uid!=cmp['attrs']['Unique ID']:raise ValueError(side+' unique ID '+ref)
            if (side=='pcb')!=(a.get('PCB Layer')=='TopLayer'):raise ValueError('wrong netlist side')
            for field in ('Nominal','Supplier','Footprint','Device'):
                if a[field]!=f[field]:raise ValueError(side+' '+ref+' '+field)
            for num,v in row['pinInfoMap'].items():pins[ref+'.'+num]=v['net']
        if pins!=expected:raise ValueError(side+' pin mismatch')
    if len(projects)!=1 or not next(iter(projects)):raise ValueError('project ID mismatch')
    return next(iter(projects))


def check_tree(root):
    issues=[]
    seen=set()
    for key,_,_,_,lanes,_,family in CASES:
        folder=root/key
        for file in ('after.epro2','schematic.enet','pcb.enet','schematic.png','pcb.png'):
            path=folder/file
            if not path.is_file() or not path.stat().st_size:
                issues.append(key+' missing '+file)
                continue
            raw=path.read_bytes()
            digest=sha256(raw).digest()
            if digest in seen:issues.append(key+' duplicate '+file)
            seen.add(digest)
            if file.endswith('.png') and not raw.startswith(bytes.fromhex('89504e470d0a1a0a')):
                issues.append(key+' invalid '+file)
            if file=='after.epro2':
                src=Path(__file__).resolve().parents[2]/'cases'/(m.title(dict(lanes=lanes,family=family))+'.epro2')
                if src.is_file() and raw==src.read_bytes():issues.append(key+' returned input instead of export')
        try:
            pid=verify_one(folder,dict(lanes=lanes,family=family))
            if pid in seen:issues.append('duplicate project ID')
            seen.add(pid)
        except Exception as exc:issues.append(key+' '+str(exc)[:120])
    return issues


if __name__=='__main__':
    issues=check_tree(Path(sys.argv[1]))
    for issue in issues:print('CHECK',issue)
    if issues:sys.exit(1)
    print('Structural check OK. Review screenshots, DRC, repour and reopen evidence manually. release=false')
