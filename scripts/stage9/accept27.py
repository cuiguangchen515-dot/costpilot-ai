"""S25–27 portable round trip. Network and subprocesses are disabled in the Python check."""
import base64
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from accept24 import ROOT, CASES, Studio, c, info, need, offline, same_design
import materials99, channels14
from studio import handle_reopen, geometry
import native25

COMMAND = '把 CH5、CH6 的电容换成 0603B103K500NT'


def call(op,p):
    raw = json.dumps(dict(op=op,archive=base64.b64encode(p.read_bytes()).decode())).encode()
    r = handle_reopen(raw)
    need(r['release'] is False and r['status']!='BLOCKED',str(r.get('reason')))
    return r


def review(p):
    r=call('inventory',p)
    need(r['readOnly'] and r['sha256']==c.bridge.sha(p) and not r['missingPCB']
         and not any(x['flags'] for x in r['rows']),'INVENTORY')
    return r


def check(src,copy):
    inv=review(src)
    item=info(copy)
    doc=c.docs(copy)
    need(not c.items(c.bridge.pcb_of(doc),'POURED'),'CACHE')
    old=c.docs(src)
    before=materials99.inspect(old,item['profile'][:-1])['rows']
    need(item['rows']==before and geometry(src)==geometry(copy),'GEOMETRY')
    need(item['filters']==channels14.filters(old) and item['counts']['pins']==inv['pads'],'FILTERS')
    need(len([v for _,v in c.items(c.page(doc),'TEXT') if ' + C' in v['value'] and v['fontWeight']])==8,'HEADINGS')
    labels=native25.silk(doc)
    need(len(labels)==inv['parts'] and all(v['fontSize']==35.43307 for v in labels.values()),'SILKS')
    shifted=sorted(k for k,v in native25.silk(old).items() if labels[k]['y']!=v['y'])
    need(shifted==['C11','C12','C15','C16'],'SHIFT')
    return dict(source=inv['sha256'],project=item,shifted=shifted,nets=len(inv['nets']),release=False,
                nativeDRC='NOT_RUN',verifiedSavingsCNY=None)


def run(k,src,d):
    d.mkdir(parents=True,exist_ok=False)
    result=call('polish',src)
    copy=d/result['file']
    copy.write_bytes(base64.b64decode(result['archive'],validate=True))
    report=check(src,copy)
    need(result['sha256']==c.bridge.sha(copy) and result['origin']['sha256']==c.bridge.sha(src),'DIGEST')
    (d/'report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print('LAYOUT',k,copy.name,report['shifted'],flush=True)
    test_editor(copy)


def test_editor(copy):
    studio=Studio()
    r=studio.respond(dict(op='reopen',archive=base64.b64encode(copy.read_bytes()).decode()))
    need(r.get('styled') and r['status']=='GENERATED','REENTRY')
    def send(op,status,**kw):
        a=studio.respond(dict(op=op,session=r['session'],revision=1,**kw))
        need(a['status']==status,str((op,a.get('reason'))))
        return a
    plan=send('preview','PREVIEW',text=COMMAND,version=0)
    need(send('inspect','INSPECTED')['archive']==r['archive'],'PREVIEW_WROTE')
    applied=send('apply','APPLIED',version=0,ticket=plan['ticket'])
    need(applied['graph']['geometry']==r['geometry'],'BOARD')
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/applied['file']
        p.write_bytes(base64.b64decode(applied['archive'],validate=True))
        a,b=info(copy),info(p)
        need([f['hz'] for f in a['filters']]==[f['hz'] for f in b['filters']],'RESPONSE')
        need([f['supplier'] for f in b['filters'][5:]]==['C57112']*3,'EDIT')
        need(native25.silk(c.docs(p))==native25.silk(c.docs(copy)),'SILK_DRIFT')
    need(send('undo','ROLLED_BACK',version=1)['archive']==r['archive'],'UNDO')
    print('REOPEN_EDIT_UNDO',copy.name,flush=True)


def audit(base):
    for k in CASES:
        d=base/k
        r=json.loads((d/'report.json').read_bytes())
        p=d/r['project']['file']
        need(p.parent==d and check(base/'native'/(k+'.epro2'),p)==r,'REPORT')
        print('MATCH',k,r['project']['sha256'][:12],flush=True)


if __name__=='__main__':
    import secrets
    sys.addaudithook(offline)
    base=ROOT/'samples27'
    for name in ('CP98_RC','CP98_BUS4'):
        print('READ_ONLY',name,review(ROOT/'refs99'/(name+'.epro2'))['pads'])
    if sys.argv[1:]==['verify']:
        audit(base)
    else:
        out=ROOT/'results'/('S27_'+secrets.token_hex(4))
        for k in sys.argv[1:] or CASES:
            need(k in CASES,'CASE')
            run(k,base/'native'/(k+'.epro2'),out/k)
    print('PASS nativeDRC=NOT_RUN release=false')
