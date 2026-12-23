"""S19-21. Exercise the offline studio, verify both main snapshots and V0 rollback."""
import base64
import json
import secrets
import sys
from pathlib import Path
from accept18 import ROOT, CASES, Studio, c, quality, offline, need, channels14, materials99, zones14
import sheet18
import engineering

COMMAND='把 CH0、CH2 和 CH4 的滤波电容改为 15 nF，同时 CH7 电容换成 0603B103K500NT'


def snapshot(path, family, edited):
    doc=c.docs(path)
    pcb=c.bridge.pcb_of(doc)
    pins=c.pin_map(pcb)
    counts=c.audit(path,pins)
    check=quality.assess(path)
    need(check['decision']=='GEOMETRY_OK' and not check['issues'],'GEOMETRY')
    sheet=c.page(doc)
    uid,=[i for i,_ in c.items(sheet,'COMPONENT') if c.children(sheet,i).get('Designator')=='C17']
    box,=[quality.sheet_box(v) for _,v in c.items(sheet,'ATTR') if v['parentId']==uid and v['key']=='Nominal']
    need(box[-1]<996 and len(pins)==len(zones14.anchors(doc)[1])==(73 if family=='ADC' else 142),'C17_OR_NET')
    rows=materials99.inspect(doc,family)['rows']
    filters=channels14.filters(doc)
    for i,part in enumerate(filters):
        want='C2170129' if edited and i in (0,2,4) else 'C57112' if edited and i==7 else 'UNBOUND'
        need(part['supplier']==want and part['nominal']==('15n' if want=='C2170129' else '10n'),'CHANNEL')
    return dict(file=path.name,sha256=c.bridge.sha(path),score=check['score'],C17Bottom=box[-1],
                rows=rows,counts=counts,filters=filters,nativeDRC='NOT_RUN',release=False)


def audit(folder):
    steps=0
    for case in CASES:
        d=folder/case
        r=json.loads((d/'report.json').read_bytes())
        need(r['case']==case and r['release'] is False and r['command']==COMMAND,'REPORT')
        need(r['trace']==expected_trace(),'TRACE')
        steps+=len(r['trace'])
        for key in ('before','after'):
            info=r[key]
            need(Path(info['file']).name==info['file'],'NAME')
            path=d/info['file']
            need(snapshot(path,case[:-1].upper(),key=='after')==info,'SNAPSHOT')
            board=c.bridge.pcb_of(c.docs(path))
            need(sum(v['use'] and v['layerType'] in ('TOP','BOTTOM','SIGNAL') for _,v in c.items(board,'LAYER'))==int(case[-1]),'LAYERS')
        a,b=[c.bridge.pcb_of(c.docs(d/r[k]['file'])) for k in ('before','after')]
        copper=lambda pcb:[t for t in pcb if t[0] not in ('META','ATTR')]
        need(c.pin_map(a)==c.pin_map(b) and copper(a)==copper(b),'COPPER')
    print('MATCH',steps,'recorded steps, 8 main snapshots | nativeDRC=NOT_RUN release=false')


def expected_trace():
    return ['ask/VALID','generate/GENERATED','preview/NEEDS_INPUT','preview/UNSUPPORTED',
            'preview/NEEDS_INPUT','preview/UNSUPPORTED','preview/PREVIEW','inspect/INSPECTED',
            'apply/APPLIED','apply/BLOCKED','study/BLOCKED','inspect/INSPECTED',
            'undo/ROLLED_BACK','restore/RESTORED','inspect/INSPECTED']


def run(case,d):
    d.mkdir(parents=True,exist_ok=False)
    family=case[:-1].upper()
    text=('四' if case[-1]=='4' else '六')+'层 '+('MCP3008 八路 ADC，3.3 V 供电，48×38 mm。' if family=='ADC'
          else '采集节点，ATtiny84A + MCP3008 + LM75B + 24LC32A + PCA9536，3.3 V 供电，74×54 mm。')
    studio=Studio()
    session=dict(session='',revision=0)
    trace=[]
    def send(op,**kw):
        r=studio.respond(dict(session,op=op,**kw))
        trace.append(op+'/'+r['status'])
        need(r['release'] is False and trace[-1]==expected_trace()[len(trace)-1],str((trace[-1],r.get('reason'))))
        return r
    def save(r,edited):
        path=d/r['file']
        path.write_bytes(base64.b64decode(r['archive'],validate=True))
        info=snapshot(path,family,edited)
        need(info['sha256']==r['sha256']==r['quality']['sha256'],'HASH')
        need(info['rows']==(r['graph']['materials']['rows'] if edited else r['materialRows']),'BOM')
        need(sheet18.view(c.docs(path))==(r['graph'] if edited else r)['diagram'],'DRAWING')
        return info
    ask=send('ask',text=text,provider='mock',confirmed=False)
    session.update(session=ask['session'],revision=ask['revision'])
    base=send('generate')
    before=save(base,False)
    for cmd in ('CH0和CH0电容改为15nF','CH2电容改为15nF，同时CH8电容改为10nF',
                'CH0和CH2电容改为15','CH0电容改为15nF，同时CH1电容改为47nF'):
        send('preview',version=0,text=cmd)
    p=send('preview',version=0,text=COMMAND)
    need([s['ref'] for s in p['plan']['steps']]==['C10','C12','C14','C17'],'STEPS')
    need(send('inspect')['archive']==base['archive'],'PREVIEW_MUTATION')
    current=send('apply',version=0,ticket=p['ticket'])
    need(current['sha256']==p['plan']['target'] and current['graph']['geometry']==base['geometry'],'EDIT')
    after=save(current,True)
    send('apply',version=1,ticket=p['ticket'])
    send('study',version=1,sha256=base['sha256'],target=family)
    need(send('inspect')['archive']==current['archive'],'STALE_MUTATION')
    need(send('undo',version=1)['archive']==base['archive'],'UNDO')
    again=send('restore',version=2,index=1,sha256=base['sha256'],target=current['sha256'])
    need(again['archive']==send('inspect')['archive']==current['archive'],'RESTORE')
    report=dict(case=case,request=text,command=COMMAND,trace=trace,before=before,after=after,
                realQuote='INCOMPLETE',verifiedSavingsCNY=None,release=False)
    (d/'report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print(case,after['file'],before['score'],after['score'],after['C17Bottom'],flush=True)


if __name__=='__main__':
    sys.addaudithook(offline)
    if sys.argv[1:]==['verify']:
        audit(ROOT/'samples21')
    else:
        folder=ROOT/'results'/('S21_'+secrets.token_hex(4))
        print(folder,flush=True)
        for key in sys.argv[1:] or CASES:
            need(key in CASES,'UNKNOWN_CASE')
            run(key,folder/key)
        if not sys.argv[1:]:
            audit(folder)
