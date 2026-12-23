"""Native round-trip acceptance for local studio S22-24."""
import base64
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from accept21 import ROOT,CASES,need,c,quality,channels14,materials99,offline,Studio
import reentry22
from replay_muse12 import same_design

GOAL='把 CH1、CH3 的截止频率调到 10.6 kHz，误差不超过 1%'
EXPECT=['GENERATED','NEEDS_INPUT','UNSUPPORTED','UNSUPPORTED','NEEDS_INPUT','PREVIEW','INSPECTED',
        'APPLIED','BLOCKED','BLOCKED','ROLLED_BACK','RESTORED','INSPECTED']


def info(p):
    d=c.docs(p)
    board=c.bridge.pcb_of(d)
    layers=sum(v['use'] and v['layerType'] in ('TOP','BOTTOM','SIGNAL') for _,v in c.items(board,'LAYER'))
    grade=quality.assess(p)
    need(grade['decision']=='GEOMETRY_OK' and not grade['issues'],'GRADE')
    counts=c.audit(p,c.pin_map(board))
    family={25:'ADC',42:'NODE'}[counts['parts']]
    return dict(file=p.name,sha256=c.bridge.sha(p),profile=family+str(layers),score=grade['score'],
                counts=counts,filters=channels14.filters(d),rows=materials99.inspect(d,family)['rows'])


def validate(case,src,d,r):
    need(r['release'] is False and r['trace']==EXPECT and r['command']==GOAL,'TRACE')
    need(c.bridge.sha(src)==r['origin']['sha256'] and r['origin']['profile']==case.upper(),'ORIGIN')
    need(r['origin']['cacheRemoved']==(4 if case.endswith('4') else 5),'FILLS')
    a,b=[d/r[k]['file'] for k in ('before','after')]
    for key,p in [('before',a),('after',b)]:
        need(p.parent==d and info(p)==r[key] and r[key]['profile']==case.upper(),'ARCHIVE')
    need(r['after']['counts']==r['before']['counts'],'COUNTS')
    x,y=[c.bridge.pcb_of(c.docs(p)) for p in (a,b)]
    copper=lambda pcb:[row for row in pcb if row[0] not in ('META','ATTR')]
    need(c.pin_map(x)==c.pin_map(y) and copper(x)==copper(y),'COPPER')
    need(r['before']['filters']==channels14.filters(c.docs(src)),'INITIAL_FILTERS')
    for i,(u,v) in enumerate(zip(r['before']['filters'],r['after']['filters'],strict=True)):
        if i in (1,3):
            need(u['nominal']=='10n' and v['supplier']=='C2170129' and abs(v['hz']/10600-1)<=.01,'GOAL')
        else:
            need(u==v,'UNRELATED')
    with TemporaryDirectory() as tmp:
        # Independently rebuild V0 from the original and reopen the edited output.
        original=reentry22.reenter(src.read_bytes(),tmp,'check0')
        need(same_design(Path(tmp)/original['file'],a),'BASE_REPLAY')
    with TemporaryDirectory() as tmp:
        again=reentry22.reenter(b.read_bytes(),tmp,'check1')
        need(same_design(Path(tmp)/again['file'],b),'EDIT_REPLAY')


def run(case,src,d):
    d.mkdir(parents=True,exist_ok=False)
    studio=Studio()
    raw=src.read_bytes()
    res=studio.respond(dict(op='reopen',archive=base64.b64encode(raw).decode()))
    need(res['status']=='GENERATED','REENTRY '+str(res.get('reason')))
    trace=[res['status']]
    def send(op,**kw):
        reply=studio.respond(dict(op=op,session=res['session'],revision=1,**kw))
        need(reply['status']==EXPECT[len(trace)] and not reply['release'],str((op,reply.get('reason'),reply['status'])))
        trace.append(reply['status'])
        return reply
    def save(reply):
        path=d/reply['file']
        path.write_bytes(base64.b64decode(reply['archive'],validate=True))
        item=info(path)
        need(item['sha256']==reply['sha256'] and reply['nativeDRC']=='NOT_RUN','DOWNLOAD')
        return item
    before=save(res)
    for text in ('CH1截止频率改为10.6','CH1截止频率设为 1 kHz，误差不超过 1%',
                 'CH8截止频率设为10600 Hz，误差不超过1%','CH1和CH1截止频率设为10600 Hz，误差不超过1%'):
        send('preview',version=0,text=text)
    p=send('preview',version=0,text=GOAL)
    need(p['plan']['frequencyGoal']['channels']==['CH1','CH3'],'CHANNELS')
    need(send('inspect')['archive']==res['archive'],'PREVIEW_WROTE')
    applied=send('apply',version=0,ticket=p['ticket'])
    need(applied['sha256']==p['plan']['target'] and applied['graph']['geometry']==res['geometry'],'GEOMETRY')
    after=save(applied)
    send('apply',version=1,ticket=p['ticket'])
    send('study',version=1,sha256=res['sha256'],target='NODE')
    need(send('undo',version=1)['archive']==res['archive'],'UNDO')
    restored=send('restore',index=1,version=2,target=after['sha256'],sha256=before['sha256'])
    need(restored['archive']==applied['archive']==send('inspect')['archive'],'RESTORE')
    report=dict(case=case,command=GOAL,trace=trace,origin=res['origin'],before=before,after=after,
                goal=p['plan']['frequencyGoal'],release=False,nativeDRC='NOT_RUN',verifiedSavingsCNY=None)
    validate(case,src,d,report)
    (d/'report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print(case,after['file'],after['score'],after['sha256'][:12],flush=True)


def audit(base):
    for case in CASES:
        d=base/case
        validate(case,base/'native'/(case+'.epro2'),d,json.loads((d/'report.json').read_bytes()))
    print('MATCH 52 recorded steps | 4 native imports | 8 copies | nativeDRC=NOT_RUN release=false')


if __name__=='__main__':
    sys.addaudithook(offline)
    base=ROOT/'samples24'
    if sys.argv[1:]==['verify']:
        audit(base)
    else:
        out=ROOT/'results'/('S24_'+secrets.token_hex(4))
        print(out,flush=True)
        for case in sys.argv[1:] or CASES:
            need(case in CASES,'CASE')
            run(case,base/'native'/(case+'.epro2'),out/case)
        print('OFFLINE_PASS release=false')
