"""Verified CP42 editor returns -> explicit local changes -> new workbench copies."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import zipfile

from core_tools import check, result
from providers import strict
import flow33
import mixed31 as m
import review36
from reentry22 import normalized
from supply38 import digest


def read_spec(title):
    check(type(title) is str and re.fullmatch(r'CP42_[FTVL]{2,4}_[YUHF]_(?:N|K|P|KP|G|KG)',title),'PROFILE54')
    _,lanes,family,code=title.split('_')
    spec=dict(lanes=lanes,family=family,header=m.header40.CODE)
    if 'K' in code:
        spec['cap']='C327204'
    if 'G' in code:
        spec['limit']='C286581'
    if 'P' in code:
        spec['limit']='C137754'
    check(m.title(spec)==title,'PROFILE54')
    return spec


def inspect(archive):
    check(type(archive) is str and len(archive)<=960000,'SIZE54')
    raw=base64.b64decode(archive,validate=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist()
        names=z.namelist()
        check(2<=len(names)<=12 and len(names)==len(set(names)) and 'project2.json' in names
              and sum(i.file_size for i in entries)<=10000000 and
              all(i.compress_type in (0,8) and not i.flag_bits&1 for i in entries),'ARCHIVE54')
        meta=strict(z.read('project2.json'))
        title=meta['title']
        spec=read_spec(title)
        check(title+'.epru' in names and all(n in ('project2.json',title+'.epru','IMAGE/') or
              re.fullmatch('IMAGE/[a-f0-9]+[.]webp',n) for n in names),'ARCHIVE54')
        check(z.testzip() is None,'ARCHIVE54')
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'input.epro2'
        path.write_bytes(raw)
        docs=m.c.docs(path)
    pcb=m.c.bridge.pcb_of(docs)
    # Every design primitive and property must survive. Only discard recomputable copper fill.
    check(normalized(docs)==normalized(m.compose(spec)),'DRIFT54')
    check(m.c.pin_map(pcb)==m.contract(spec)[0],'DRIFT54')
    fills=list(m.items(pcb,'POURED'))
    ids=[json.loads(k) for k,_ in fills]
    check(not fills or (sorted(ids)==sorted([['POURED',i] for i,_ in m.items(pcb,'POUR')])
          and all(any(path['fill'] and path['path'] for path in v['pourFill']) for _,v in fills)),'FILL54')
    project=m.generate(spec)
    fingerprint=hashlib.sha256(raw).hexdigest()
    evidence=project['native'].get('evidence',{})
    info=dict(file=project['file'],inputSHA256=fingerprint,counts=project['counts'],
              lanes=spec['lanes'],discardedFills=len(fills),design='MATCH',requiresRepour=True,
              historical=evidence if evidence.get('afterSHA256')==fingerprint else None)
    if fingerprint=='ff4544d57bd398931e6f55b41b1a3fc5dad1f9ef9977b2ee5728319d0fe7f0dd':
        info['s54Original']=True
    return project,info


def calculate(src,info,text,count,cap):
    check(type(count) is int and 1<=count<=10000,'COUNT54')
    check(type(cap) is int and 0<cap<=10**11,'CAP54')
    check(type(text) is str and len(text)<=240 and
          all(re.match(r'^\s*(?:把|将)?(?:CH|通道)[1-4]',s,re.I) for s in re.split('[,，;；、]',text)),
          'EDIT54')
    old=src['spec']
    new=flow33.interpret(text,old)
    check(old['family']==new['family'] and old['header']==new['header'] and
          old['lanes']!=new['lanes'],'EDIT54')
    dst=m.generate(new)
    check(dst['origin']['allMainland'],'BRAND54')
    changes=[dict(channel=i,before=m.MODE[a],after=m.MODE[b])
             for i,(a,b) in enumerate(zip(old['lanes'],new['lanes']),1) if a!=b]
    def rows(obj):
        return {r['ref']:r for r in obj['rows']}
    def diff(a,b):
        return {k:[a.get(k),b.get(k)] for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}
    bom=diff(rows(src),rows(dst))
    pins=diff(m.contract(old)[0],m.contract(new)[0])
    q=review36.review(dst,src,count,None)
    before,after=(q[k]['scenarioBOM'] for k in ('previous','current'))
    check(before is not None and after is not None and q['currency']=='USD' and
          q['referenceDelta'] is None and q['reason']=='CIRCUIT_CHANGED','PRICE54')
    report=dict(schema='CP54.1',source=info,changes=changes,text=text,targetFile=dst['file'],
                targetSpec=new,counts=dst['counts'],bom=bom,pins=pins,boards=count,
                sourcePrice=before,targetPrice=after,capUSD=cap,headroom=cap-after,
                unitScale=10000,currency='USD',priceBasis=q['source'],priceSHA256=q['bookSHA256'],
                mainland=dst['origin']['mainland'],decision='READY' if after<=cap else 'OVER_BUDGET',
                comparison='CIRCUIT_CHANGED',verifiedSavings=None,boardQuote='INCOMPLETE',
                allowPurchase=False,release=False,nativeStatus='NOT_RUN',requiresRepour=True)
    return dst,report


def respond(body):
    from studio import fail
    op=body.get('action')
    compare=body.get('op')=='native57'
    try:
        fields={'op','action','source'}
        if op=='replay':
            fields.update(('archive','raw'))
        if op in ('preview','confirm'):
            fields.update(('text','boards','capUSD'))
            if compare: fields.add('minRating')
        if op=='confirm':
            fields.add('ticket')
        check(set(body)==fields and op in ('inspect','preview','confirm','replay'),'FIELDS')
        src,info=inspect(body['source'])
        if op=='inspect':
            return result('INSPECTED',info=info)
        if op=='replay':
            check(type(body['raw']) is str and len(body['raw'].encode())<=64000,'REPLAY54')
            saved=strict(body['raw'].removeprefix('\ufeff'))
            request=saved['report']
        else:
            request=body
        args=(src,info,request['text'],request['boards'],request['capUSD'])
        if compare:
            import native57
            dst,report=native57.compare(*args,request['minRating'])
        else:
            dst,report=calculate(*args)
        ticket=digest(report)
        if op=='preview':
            return result('PREVIEW',report=report,ticket=ticket)
        check(report['decision']!='KEEP','KEEP57')
        check(report['decision']=='READY','BUDGET54')
        if op=='replay':
            opened=m.recover(body['archive'])
            check(opened['spec']==dst['spec'] and opened['rows']==dst['rows'],'REPLAY54')
            expected=dict(report=report,ticket=ticket,targetSHA256=opened['sha256'])
            check(digest(expected)==digest(saved),'REPLAY54')
            return result('MATCH',report=report,sha256=opened['sha256'])
        check(ticket==body['ticket'],'STALE54')
        check(m.recover(dst['archive'])==dst,'READBACK54')
        receipt=dict(report=report,ticket=ticket,targetSHA256=dst['sha256'])
        return result('GENERATED',previous=src,project=dst,receipt=receipt)
    except Exception as exc:
        if op=='replay':
            return fail('REPLAY54')
        known={'RATING57','KEEP57','NO_OPTION57','EDIT57','RANGE57','DESIGN57','FIELDS','ARCHIVE54','PROFILE54','DRIFT54','FILL54','SIZE54','EDIT54','BRAND54',
               'STALE54','PRICE54','BUDGET54','CAP54','COUNT54','NO_CHANGE','DUPLICATE_OR_RANGE',
               'UNSUPPORTED_TEXT','FAMILY','READBACK54'}
        return fail(str(exc) if str(exc) in known else 'IMPORT54')
