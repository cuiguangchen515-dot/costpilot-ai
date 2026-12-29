"""Check RC1 native evidence. No EDA automation, downloads or release decisions."""
from pathlib import Path
import hashlib,json,sys,zipfile,argparse


def offline(event,args):
    if event.startswith(('socket.','subprocess.','os.spawn','os.exec','os.system','os.startfile')):
        raise PermissionError('offline only')


def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def get(path,limit=32000000):
    need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=limit,path.name+' size')
    return path.read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def project(path):
    data=get(path)
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        need(len(names)==len(set(names))<=16 and sum(x.file_size for x in z.infolist())<64000000 and
             sum(n.endswith('.epru') for n in names)==1 and z.testzip() is None,'invalid epro2 '+path.name)
    return digest(data)


def accepted_files(folder):
    names=('before.epro2','after.epro2','drc1.pdf','drc2.pdf','schematic.enet','pcb.enet',
           'schematic.png','pcb.png','review.json','notes.md')
    missing=[k for k in names if not (folder/k).is_file()]
    need(not missing,'missing '+', '.join(missing))
    need(get(folder/'notes.md',100000).decode('utf-8-sig').strip(),'empty notes')
    for n in ('before','after'):
        project(folder/(n+'.epro2'))
    pdfs=[get(folder/n) for n in ('drc1.pdf','drc2.pdf')]
    need(pdfs[0]!=pdfs[1] and all(p.startswith(b'%PDF-') and len(p)>1024 for p in pdfs),'DRC PDFs')
    for n in ('schematic','pcb'):
        json.loads(get(folder/(n+'.enet')))
        png=get(folder/(n+'.png'))
        need(len(png)>1024 and png.startswith(bytes.fromhex('89504e470d0a1a0a')),'PNG '+n)
    return json.loads(get(folder/'review.json',100000))


def run(root,out,kit,inputs):
    manifest=get(root/'cases.json')
    need(digest(manifest)=='12bc410be766b820ade4fcaf4d745e1464620277b9a288cf19ed815170de9cd9','case manifest changed')
    m=json.loads(manifest)
    if kit:
        sys.path[:0]=[str(kit/'scripts'/'stage9'),str(kit/'brain')]
        from edit_review import native
        import quality,core_tools
    errors=0
    for key,row in m.items():
        try:
            src=root/'input'/row['file']
            need(project(src)==row['sha256'],'input digest')
            ident={k:row[k] for k in ('file','family','sha256')}
            if kit:
                doc=core_tools.docs(src)
                pcb=core_tools.bridge.pcb_of(doc)
                need(core_tools.audit(src,core_tools.pin_map(pcb))==row['counts'],'input counts')
                score=quality.assess(src)
                need(score['score']==row['score'] and score['decision']=='GEOMETRY_OK','input geometry')
            if inputs:
                print(key,'INPUT_ONLY',row['counts']['pins'],'pads','DRC=NOT_CHECKED')
                continue
            folder=out/key
            facts=accepted_files(folder)
            need(isinstance(facts,dict) and all(facts.get(k)==v for k,v in ident.items()),'identity')
            for field in ('saved','closedBoth','reopened','noManualEdits','textClear','silkClear'):
                need(facts.get(field) is True,field+' missing or negative')
            for field in ('first','second'):
                record=facts.get(field)
                need(record==dict(items=126,errors=0,ratsnest=0) and
                     all(type(x) is int for x in record.values()),field+' missing or requires manual review')
            if not kit:
                print(key,'FILES_PRESENT_ONLY / run --kit for engineering comparison')
                continue
            native(src,folder)
            for tag in ['before','after']:
                other=quality.assess(folder/(tag+'.epro2'))
                need(dict(other,sha256=score['sha256'])==score,'geometry drift '+tag)
            state=quality.acceptance(score,facts,ident)
            need(state=='RECORDS_MATCH_PENDING_VISUAL_REVIEW',state)
            print(key,'PENDING_HUMAN_REVIEW of DRC, images and log')
        except Exception as e:
            print(key,'BLOCKED',str(e)[:350])
            errors+=1
    print('release=false / no automatic DRC claim')
    return int(errors>0)


if __name__=='__main__':
    sys.addaudithook(offline)
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs',action='store_true')
    parser.add_argument('--kit',type=Path,help='trusted RC1 portable root only')
    parser.add_argument('--return-dir',type=Path)
    a=parser.parse_args()
    root=Path(__file__).resolve().parent
    sys.exit(run(root,a.return_dir or root/'return',a.kit.resolve() if a.kit else None,a.inputs))
