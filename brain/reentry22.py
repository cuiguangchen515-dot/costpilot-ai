"""Local re-entry for previously exported CostPilot ADC and NODE designs."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import core_tools as c
import engineering as e
import channels14
import quality
import materials99
import sheet18
from providers import strict

LIMIT=800000


def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def normalized(doc):
    # Disregard only serialization order and the repour cache. IDs, coordinates, layers,
    # net names, rules and every part attribute are still compared with the template.
    return {key:Counter((kind,uid,json.dumps(v,sort_keys=True,allow_nan=False))
                        for kind,uid,v in rows if not (key[0]=='PCB' and kind=='POURED'))
            for key,rows in doc.items()}


def reenter(raw, folder, suffix=None, *, polish=False):
    need(0<len(raw)<=LIMIT,'SIZE')
    path=Path(folder)/'source.epro2'
    path.write_bytes(raw)
    with ZipFile(path) as z:
        names=z.namelist()
        need(len(names)==len(set(names)) and 2<=len(names)<=12,'ARCHIVE')
        need(sum(i.file_size for i in z.infolist())<=10000000 and
             all(i.compress_type in (0,8) and not i.flag_bits&1 for i in z.infolist()),'SIZE')
        meta=strict(z.read('project2.json'))
        title=meta['title']
        need(re.fullmatch('[A-Za-z0-9_-]{1,70}',title) and title+'.epru' in names,'TITLE')
        need(all(n in ('project2.json',title+'.epru','IMAGE/') or
                 re.fullmatch(r'IMAGE/[a-f0-9]+\.webp',n) for n in names),'EXTRA')
        need(z.testzip() is None,'CRC')
    doc=c.docs(path)
    board=c.bridge.pcb_of(doc)
    count=len(c.attrs(board))
    family={25:'ADC',42:'NODE'}.get(count)
    layers=sum(v['use'] and v['layerType'] in ('TOP','BOTTOM','SIGNAL') for _,v in c.items(board,'LAYER'))
    need(family and layers in (4,6),'PROFILE')
    params=e.one(x for x in c.CATALOG[family] if x['layers']==layers)
    need(c.validate(params)['status']=='VALID','PARAMS')
    dest=Path(folder)/(('CP27_' if polish else 'CP22_')+family+str(layers)+'_'+(suffix or secrets.token_hex(5))+'.epro2')
    template=Path(folder)/'template.epro2'
    c._materialize(params,template,organized=True)
    expected=c.docs(template)
    bank=channels14.bank(expected)
    for i in range(10,18):
        ref='C'+str(i)
        part=e.triple(e.slot(doc,ref)[0])
        need(part in bank.values(),'PART')
        e.amend(expected,ref,part,title)
    def heading(d):
        return e.one(v for _,v in c.items(c.page(d),'TEXT') if 'Analog inputs' in v['value'])
    # Edited designs contain a generated filter annotation, fresh V0 may omit it.
    caption=heading(expected)['value']
    rows=channels14.filters(expected)
    annotated=caption+'   /   1k and '+' + '.join(sorted({x['nominal'] for x in rows}))+' low-pass filters'
    if heading(doc)['value']==annotated:
        heading(expected)['value']=annotated
    from native25 import match_view, style
    moved,styled=match_view(doc,expected)
    need(normalized(doc)==normalized(expected),'DESIGN_DRIFT')
    fills=c.items(board,'POURED')
    if fills:
        ids=[i for i,_ in c.items(board,'POUR')]
        need(Counter(tuple(json.loads(i)) for i,_ in fills)==Counter(('POURED',i) for i in ids)
             and all(any(t['fill'] and t['path'] for t in v['pourFill']) for _,v in fills),'CACHE')
    layout={}
    if polish:
        need(not styled,'ALREADY_STYLED')
        layout=style(expected)
    # Re-encode only the verified model using trusted project and document headers.
    for (kind,_),records in expected.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            e.one(v for _,v in c.items(records,'META'))['title']=dest.stem
    need(c.sync_new_frame(expected,dest.stem),'FRAME')
    c.bridge.encode(template,expected,dest)
    counts=c.audit(dest,c.pin_map(board))
    after=c.docs(dest)
    grade=quality.assess(dest)
    need(after==expected and channels14.filters(after)==rows and grade['decision']=='GEOMETRY_OK','READBACK')
    need(materials99.inspect(doc,family)['rows']==materials99.inspect(after,family)['rows'],'BOM')
    from studio import geometry
    origin=dict(sha256=hashlib.sha256(raw).hexdigest(),profile=family+str(layers),cacheRemoved=len(fills),
                pins=counts['pins'],design='MATCH',nativeDRC='NOT_INHERITED')
    return c.result('GENERATED',parameters=params,file=dest.name,archive=base64.b64encode(dest.read_bytes()).decode(),
                    sha256=c.bridge.sha(dest),quality=grade,counts=counts,origin=origin,requiresRepour=True,
                    diagram=sheet18.view(after),geometry=geometry(dest),materialRows=materials99.inspect(after,family)['rows'],
                    nativeDRC='NOT_RUN',mode='REOPENED_COPY',layout27=layout,
                    movedLabels=moved,styled=styled or polish)


def load(encoded):
    if type(encoded)!=str or len(encoded)>1066668:
        raise ValueError('SIZE')
    with TemporaryDirectory() as folder:
        return reenter(base64.b64decode(encoded,validate=True),folder)
