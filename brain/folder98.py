"""Read-only adapter for the indexed subset of JLCEDA Pro folder projects.
No project script or link is executed. Raw identifiers stay in process.
"""
from collections import Counter
from pathlib import Path
import hashlib
import json
import math
import zipfile

class Stop(ValueError):
    pass

def need(flag,code):
    if not flag:
        raise Stop(code)

def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,'DUPLICATE_KEY')
        d[k]=v
    return d

def bad_number(_):
    raise Stop('INVALID_NUMBER')

def parse(s):
    return json.loads(s,object_pairs_hook=unique,parse_constant=bad_number)

def regular(p):
    need(not p.is_symlink() and not getattr(p,'is_junction',lambda:False)(),'LINK')
    return p

def read(p):
    need(regular(p).is_file() and 0<p.stat().st_size<=32_000_000,'FILE_SIZE')
    return p.read_bytes()

def docs(data):
    result={}
    current=None
    decoder=json.JSONDecoder(object_pairs_hook=unique,parse_constant=bad_number)
    for line in data.decode('utf-8-sig').splitlines():
        if not line.strip():continue
        h,end=decoder.raw_decode(line)
        need(line[end:end+2]=='||','DELIMITER')
        body=line[end+2:].removesuffix('|')
        k=h['type']
        if k=='DOCHEAD':
            head=parse(body)
            key=head['docType'],head['uuid']
            need(key not in result,'DUPLICATE_DOCUMENT')
            current=result[key]={}
            continue
        need(current is not None,'HEADER_REQUIRED')
        key=k,h.get('id')
        need(key not in current,'DUPLICATE_ROW')
        # Deletion/empty records do not represent active objects.
        current[key]=parse(body) if body else ({} if k=='NET' else None)
    return {k:[(kind,i,v) for (kind,i),v in rows.items() if v is not None] for k,rows in result.items()}

def rows(page,kind):
    return [(uid,v) for t,uid,v in page if t==kind]

def single(seq):
    vals=list(seq)
    need(len(vals)==1,'EXPECTED_ONE')
    return vals[0]

def attributes(page):
    comps=dict(rows(page,'COMPONENT'))
    flags={}
    for _,a in rows(page,'ATTR'):
        if a.get('key') not in ('Designator','Footprint','Device','Nominal'):continue
        i=a.get('parentId')
        if i not in comps:
            need(a['key']!='Designator','ORPHAN')
            continue
        info=flags.setdefault(i,{})
        need(a['key'] not in info,'DUPLICATE_ATTRIBUTE')
        info[a['key']]=a.get('value')
    designators={i:a['Designator'] for i,a in flags.items() if a.get('Designator')}
    need(all(type(r)==str and r.strip() for r in designators.values()),'REFERENCE')
    need(len(set(designators.values()))==len(designators),'DUPLICATE_REFERENCE')
    return comps,flags,designators

def pin_id(v):
    key=parse(v)
    need(isinstance(key,list) and len(key)==4 and key[0]=='PAD_NET','PAD_ID')
    return key[1],str(key[2])

def number(x):
    need(type(x) in (float,int) and math.isfinite(x),'COORDINATE')
    return round(x,5)

def signature(page):
    comps,flags,names=attributes(page)
    need(len(names)==len(comps),'PCB_DESIGNATORS')
    parts={}
    for i,v in comps.items():
        attr=flags[i]
        parts[names[i]]=(attr.get('Device'),attr.get('Footprint'),attr.get('Nominal'),
                         v.get('attrs',{}).get('Channel ID'),v.get('attrs',{}).get('Unique ID'),
                         v['layerId'],number(v['x']),number(v['y']),number(v['angle']))
    pads=unique(((names[i],n),row['padNet']) for k,row in rows(page,'PAD_NET') for i,n in [pin_id(k)])
    nets={parse(i)[1] for i,_ in rows(page,'NET')}
    def by(kind,fields):
        return Counter(json.dumps([v[f] for f in fields],sort_keys=True,ensure_ascii=False)
                       for _,v in rows(page,kind))
    return dict(parts=parts,pads=pads,nets=nets,
                tracks=by('LINE',('layerId','netName','startX','startY','endX','endY','width')),
                vias=by('VIA',('netName','centerX','centerY','holeDiameter','viaDiameter')),
                outline=by('POLY',('layerId','path','width')),
                zones=by('POUR',('layerId','netName','path')),
                stack=Counter((k,v['layerType']) for k,v in rows(page,'LAYER') if v.get('use')))

def summarize(sheets,pcb):
    refs=[r for sheet in sheets for r in attributes(sheet)[2].values()]
    need(len(set(refs))==len(refs),'MULTIPART_OR_DUPLICATE')
    p=signature(pcb)
    ids=[item[3] for item in p['parts'].values()]
    valid=[i for i in ids if isinstance(i,str) and i.strip()]
    report=dict(pages=len(sheets),schematicParts=len(refs),wires=sum(len(rows(s,'WIRE')) for s in sheets),
                schematicLines=sum(len(rows(s,'LINE')) for s in sheets),
                pcbParts=len(ids),pads=len(p['pads']),nets=len(p['nets']),channels=len(set(valid)),
                tracks=len(rows(pcb,'LINE')),vias=len(rows(pcb,'VIA')),zones=len(rows(pcb,'POUR')))
    if not ids:
        need(not any(report[k] for k in ['pads','tracks','vias','zones']),'EMPTY_PCB_WITH_COPPER')
        return report,p,'SCHEMATIC_ONLY' if refs else 'EMPTY'
    need(set(refs)==set(p['parts']),'SCH_PCB_REFS')
    need(len(set(valid))==len(ids),'CHANNELS')
    need({r for r,n in p['pads']}==set(refs) and all(v and v in p['nets'] for v in p['pads'].values()),'PAD_NETS')
    return report,p,'FOLDER_READ'

def scan(idx):
    idx=Path(idx).absolute()
    need(idx.suffix.lower()=='.eprj3','EXTENSION')
    base=idx.parent
    regular(base)
    for parent in base.parents:regular(parent)
    blob=read(idx)
    data=parse(blob.decode('utf-8-sig'))
    need(data.get('format')=='folder','FORMAT')
    profile=data['profile']
    need(all(type(profile[k])==dict for k in ['boards','sheets','schematics','pcbs']),'PROFILE')
    need(1<=len(profile['sheets'])<=64 and len(profile['pcbs'])==1,'SINGLE_PCB_REQUIRED')
    files=[]
    for kind,ext in [('sch','.esch2'),('pcb','.epcb2')]:
        root=regular(base/kind)
        need(root.is_dir(),'MISSING_DIRECTORY')
        for entry in root.iterdir():
            if regular(entry).is_dir() and kind=='sch':
                for child in entry.iterdir():
                    if regular(child).suffix.lower()==ext:files.append(child)
            elif entry.suffix.lower()==ext:
                files.append(entry)
    need(len(files)==len(profile['sheets'])+1 and sum(p.stat().st_size for p in files)<=96_000_000,'FILE_SET')
    digest=hashlib.sha256(blob)
    sheets={}
    pcb=None
    for f in sorted(files):
        raw=read(f)
        digest.update(hashlib.sha256(raw).digest())
        d=docs(raw)
        kind,uid=single(k for k in d if k[0] in ('PCB','SCH_PAGE'))
        page=d[kind,uid]
        _,meta=single(rows(page,'META'))
        if kind=='SCH_PAGE':
            item=profile['sheets'][uid]
            parent=item['schematic_uuid']
            need(uid not in sheets and f.suffix.lower()=='.esch2' and item['uuid']==uid and
                 parent==meta['schematic'] and profile['schematics'][parent]['uuid']==parent,'SHEET_INDEX')
            sheets[uid]=page
        else:
            item=profile['pcbs'][uid]
            need(pcb is None and f.suffix.lower()=='.epcb2' and item['uuid']==uid and
                 item['board']==meta['board'] and item['board'] in profile['boards'],'PCB_INDEX')
            pcb=(uid,page)
    need(pcb and set(sheets)==set(profile['sheets']),'INDEX_INCOMPLETE')
    report,sig,state=summarize(list(sheets.values()),pcb[1])
    return dict(report=report,state=state,signature=sig,uid=pcb[0],digest=digest.digest())

def compare(scan_result,reference):
    need(scan_result['state']=='FOLDER_READ','NO_PCB')
    with zipfile.ZipFile(regular(Path(reference))) as z:
        info=single(i for i in z.infolist() if i.filename.endswith('.epru'))
        need(0<info.file_size<=32_000_000,'REFERENCE_SIZE')
        d=docs(z.read(info))
    page=single(v for (k,_),v in d.items() if k=='PCB')
    expected=signature(page)
    for k,v in expected.items():
        need(scan_result['signature'][k]==v,'DIFF_'+k.upper())
    return 'PCB_FIELDS_MATCH'
