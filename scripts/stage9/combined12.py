"""Single offline replay used by the portable kit and the source checkout."""
import base64,hashlib,json,sys,tempfile,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(ROOT/'scripts/stage9')]
for key in ('COSTPILOT_PRICE_BOOK','DEEPSEEK_API_KEY','COSTPILOT_ALLOW_LIVE'):
    os.environ.pop(key,None)
from closeout import matrix
from studio import Studio
from editor import Editor
from engineering import core as c,slot
from rc_offers import require
import compare12,quality,bus_layout
from review_r42 import reviewed_v2

def dump(path,obj):
    path.write_bytes((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())

def saved(folder,obj):
    data=base64.b64decode(obj['archive'],validate=True)
    require(obj['release'] is False and obj['nativeDRC']=='NOT_RUN' and
            obj['sha256']==hashlib.sha256(data).hexdigest(),'OUTPUT')
    p=folder/obj['file']
    with p.open('xb') as f:
        f.write(data)
    return p

def profile(folder,params):
    family=params['id']
    key=family+str(params.get('layers',''))
    require(c.validate(params)['status']=='VALID','VALID')
    path=folder/('CPAI1_'+key+'_control.epro2')
    c._materialize(params,path)
    editor=Editor(family,path.name,path.read_bytes())
    source=editor.stack[0]
    grade=quality.assess(path)
    def copy(op):
        result=editor.run(dict(op=op,version=0,sha256=source.digest))
        require(result['status']=='CANDIDATE' and result['source']==source.digest and
                editor.stack==[source] and editor.version==0,'COPY')
        p=path if result['sha256']==source.digest else saved(folder,result)
        report=quality.assess(p)
        require(report==result['quality'] and report['decision']=='GEOMETRY_OK' and
                not report['issues'] and not bus_layout.projections(c.bridge.pcb_of(c.docs(p))),'READABILITY_'+key)
        return result,p
    result,p=copy('optimize')
    c.audit(p,c.pin_map(c.bridge.pcb_of(c.docs(path))))
    opt=result['optimization']
    case=dict(profile=key,control=path.name,controlSha256=source.digest,output=p.name,
              sha256=result['sha256'],before=grade['score'],after=result['quality']['score'],
              moved=[r['ref'] for r in opt['moves']],overlapBefore=opt['overlapsBefore'],
              overlapAfter=opt['overlapsAfter'],nativeDRC='NOT_RUN',gate='GEOMETRY_OK')
    if family in ('BUS','ADC'):
        new,n=copy('compose')
        target=new['combination']['target']
        require(target['layers']==params['layers'] and target['id']=='NODE' and
                c.validate(target)['status']=='VALID','COMBINATION')
        case['combination']=dict(new['combination'],file=n.name,sha256=new['sha256'])
    print(key,grade['score'],'->',case['after'],'labels',len(opt['moves']),flush=True)
    return case

def flow(folder):
    app=Studio()
    demand=json.loads((ROOT/'brain/demands.json').read_bytes())[1]['text']
    turn=app.respond(dict(op='ask',session='',revision=0,provider='mock',confirmed=False,text=demand))
    require(turn['status']=='VALID','RC_VALID')
    def send(op,**args):
        return app.respond(dict(op=op,session=turn['session'],revision=1,**args))
    base=send('generate')
    p=saved(folder,base)
    original=send('demo',count=3)
    require(original.get('rows') and original['release'] is False,'BASE_PRICE')
    text='把 R1 改为 68 kΩ，同时把 C1 换成 C0603C153K1RACTU'
    preview=send('preview',version=0,text=text)
    require(preview['status']=='PREVIEW' and len(preview['plan']['steps'])==2,'PLAN')
    require(send('inspect')['sha256']==base['sha256'],'PREVIEW_MUTATION')
    changed=send('apply',version=0,ticket=preview['ticket'])
    require(changed['status']=='APPLIED' and changed['sha256']==preview['plan']['target'],'APPLY')
    q=saved(folder,changed)
    before,after=map(c.docs,(p,q))
    c.audit(q,c.pin_map(c.bridge.pcb_of(before)))
    for step in preview['plan']['steps']:
        attrs=slot(after,step['ref'])[0]
        require(all(attrs[k]==v for k,v in step['new'].items()),'MATERIAL')
    def quote(demo):
        return send('reprice',version=1,sha256=changed['sha256'],demo=demo,count=3)
    simulated,real=quote(True),quote(False)
    require(simulated['status']=='ESTIMATED' and len(simulated['editQuote']['changes'])==2
            and not simulated['comparison']['optimizationEligible'],'NEW_QUOTE')
    require(real['status']=='QUOTE_INCOMPLETE' and all(r['totalCNY'] is None for r in real.get('rows',[])),'NO_BOOK')
    restored=send('undo',version=1)
    require(restored['archive']==base['archive'] and restored['version']==2,'UNDO')
    again=send('demo',count=3)
    require(again['rows']==original['rows'],'UNDO_PRICE')
    return dict(demand=demand,command=text,original=p.name,edited=q.name,plan=preview['plan'],
                beforeDemo=original['rows'],afterDemo=simulated['rows'],actual=real['status'],
                archiveUndo='MATCH',quoteUndo='MATCH',nativeDRC='NOT_RUN',release=False)

def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    evidence=ROOT/'evidence99/Muse_return_S9_R42_Web_v2.zip'
    if evidence.exists():
        require(reviewed_v2(evidence)==json.loads((ROOT/'evidence99/r42_web_v2.json').read_bytes()),'S9_RECEIPT')
    with tempfile.TemporaryDirectory() as tmp:
        cases=matrix(Path(tmp))
    rc=flow(folder)
    dump(folder/'RC_flow.json',rc)
    tests=[profile(folder,p) for profiles in c.CATALOG.values() for p in profiles]
    require(len(tests)==12 and sum('combination' in x for x in tests)==4,'COVERAGE')
    ledger=compare12.template()
    (folder/'quotes.csv').write_bytes(ledger)
    check=compare12.compare(ledger)
    require(check['status']=='INCOMPLETE' and check['verifiedSavingsCNY'] is None,'COST')
    result=dict(status='OFFLINE_PASS',s9Evidence='MATCH' if evidence.exists() else 'NOT_SUPPLIED',
        cases=cases,profiles=tests,rcFlow='RC_flow.json',comparison=check,nativeDRC='NOT_RUN',
        muse='PENDING',release=False)
    dump(folder/'report.json',result)
    print('PASS offline cases=10 profiles=12 combinations=4 RC=2 edits+reprice+undo release=false',folder)

if __name__=='__main__':
    import secrets
    run(ROOT/'results'/('combined_'+secrets.token_hex(4)))
