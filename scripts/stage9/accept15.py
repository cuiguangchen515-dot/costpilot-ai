"""In-process acceptance. No browser, external model or native DRC. Only project-owned local quote.cjs."""
import base64,hashlib,json,os,secrets,sys
from pathlib import Path
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(ROOT/'scripts/stage9')]
for name in ('DEEPSEEK_API_KEY','COSTPILOT_ALLOW_LIVE','COSTPILOT_PRICE_BOOK'):
    os.environ.pop(name,None)
from studio import Studio
import core_tools as c,quality,engineering as eng
from zones14 import anchors
from rc_offers import require
from decision15 import calculate

def save(d,r):
    data=base64.b64decode(r['archive'],validate=True)
    require(r['nativeDRC']=='NOT_RUN' and hashlib.sha256(data).hexdigest()==r['sha256']==r['quality']['sha256'],'DIGEST')
    path=d/r['file']
    with path.open('xb') as f:f.write(data)
    require(quality.assess(path)==r['quality'],'QUALITY')
    return path

def run(kind,folder):
    folder.mkdir(parents=True,exist_ok=False)
    demands=json.loads((c.HERE/'demands.json').read_bytes())
    api=Studio()
    session=dict(session='',revision=0)
    trace=[]
    def send(op,status,**kwargs):
        r=api.respond(dict(session,op=op,**kwargs))
        require(r['status']==status and r['release'] is False,
                str((op,status,r['status'],r.get('reason'),r.get('question'))))
        trace.append({k:r[k] for k in ('status','version','sha256','reason','file') if k in r}|{'op':op})
        if op=='ask':session.update(session=r['session'],revision=r['revision'])
        return r
    def preview(t,v,status='PREVIEW'):
        return send('preview',status,version=v,text=t)
    def apply(pre,v):
        r=send('apply','APPLIED',version=v,ticket=pre['ticket'])
        require(r['sha256']==pre['plan']['target'],'APPLY')
        return r
    def assess(r,simulation):
        return send('assess','ASSESSMENT',version=r.get('version',0),sha256=r['sha256'],count=3,demo=simulation)
    def candidate(op,r):
        obj=send(op,'CANDIDATE',version=r.get('version',0),sha256=r['sha256'])
        require(obj['source']==r['sha256'] and obj['quality']['decision']=='GEOMETRY_OK','COPY')
        save(folder,obj)
        return obj
    commands={'rc':demands[1]['text'],'node':demands[4]['text'],'bus':demands[3]['text'],
              'adc':'四层 MCP3008 八路 ADC，3.3 V 供电，48×38 mm。'}
    text=commands[kind]
    ask=send('ask','VALID',provider='mock',confirmed=False,text=text)
    base=send('generate','GENERATED')
    path=save(folder,base)
    doc=c.docs(path)
    original=c.pin_map(c.bridge.pcb_of(doc))
    require([x['tool'] for x in base['trace']]==['validate','generate'],'ORDER')
    result=dict(case=kind,text=text,parameters=ask['parameters'],trace=trace,release=False,verifiedSavingsCNY=None,
                nativeDRC='NOT_RUN',browser='NOT_RUN',priceSource='NONE')
    snap=send('inspect','INSPECTED')
    require(snap['timeline'][0]['sha256']==base['sha256'],'V0')
    if kind=='rc':
        missing=assess(base,False)
        require(missing['candidate']['lineDelta'] is None and missing['verifiedSavingsCNY'] is None,'NO_PRICE')
        demo=assess(base,True)
        require(demo['candidate']['lineDelta']=='0.00' and len(demo['tiers'])==3,'DEMO')
        require(next(x for x in demo['tiers'] if x['tier']=='guard')['block'],'GUARD')
        em=api.sessions[session['session']]['editor']
        book=dict(prices={'C6261804':['1.25','1.80'],'C2170129':['0.65','0.80']})
        whatif=calculate(ask['parameters'],em,3,False,book)
        require(whatif['candidate']['lineDelta']=='-1.80' and whatif['candidate']['boardDelta'] is None
                and whatif['verifiedSavingsCNY'] is None,'ROW_ONLY')
        a=preview(demo['candidate']['command'],0)
        require(send('inspect','INSPECTED')['sha256']==base['sha256'],'PREVIEW_WRITE')
        first=apply(a,0)
        p1=save(folder,first)
        require(eng.metric(c.docs(p1),'RC')==eng.metric(doc,'RC'),'NOMINAL')
        second=apply(preview('把 R1 改为 68 kΩ',1),1)
        p2=save(folder,second)
        require(eng.metric(c.docs(p2),'RC')['value']==156.034,'RC_CHANGED')
        c.audit(p2,original)
        rp=send('reprice','ESTIMATED',version=2,sha256=second['sha256'],count=3,demo=True)
        require(len(rp['editQuote']['changes'])==2 and all(v['deltaCNY']=='0.75' for v in rp['rows']),'REPRICE')
        token=preview('R1 改为 10 kΩ',2)
        restored=send('restore','RESTORED',version=2,index=0,target=base['sha256'],sha256=second['sha256'])
        require(restored['archive']==base['archive'] and len(restored['timeline'])==4,'RESTORE')
        require(send('apply','BLOCKED',version=3,ticket=token['ticket'])['reason']=='PREVIEW_REQUIRED','TICKET')
        require(send('assess','BLOCKED',version=2,sha256=second['sha256'],demo=True,count=3)['reason']=='STALE_EDIT','STALE')
        resume=send('restore','RESTORED',version=3,index=2,target=second['sha256'],sha256=base['sha256'])
        require(resume['archive']==second['archive'],'REDO')
        undo=send('undo','ROLLED_BACK',version=4)
        require(undo['archive']==first['archive'],'UNDO')
        preview('R1改为68kΩ，同时把C1改为10',5,'NEEDS_INPUT')
        preview('删除 R1',5,'UNSUPPORTED')
        require(send('inspect','INSPECTED')['sha256']==first['sha256'],'ATOMIC')
        result.update(versions=undo['timeline'],sameNominal=first['file'],dualChange=second['file'],
                      priceMissing=missing,simulationOnly=demo,simulatedEdit=rp['rows'])
    elif kind=='bus':
        copy=candidate('organize',base)
        modified=c.docs(folder/copy['file'])
        require(len(anchors(modified)[1])==49 and len(copy['zones']['groups'])==6,'STUBS')
        c.audit(folder/copy['file'],original)
        corrupt=deepcopy(modified)
        c.items(c.page(corrupt),'LINE')[0][1]['endX']+=1
        try:anchors(corrupt)
        except ValueError:pass
        else:raise ValueError('DRIFT_NOT_BLOCKED')
        node=candidate('compose',base)
        require(node['combination']['target']['layers']==4 and node['combination']['target']['id']=='NODE','COMPOSE')
        require(send('inspect','INSPECTED')['sha256']==base['sha256'],'SOURCE')
        result.update(zones=copy['zones'],nativeSample=copy['file'],composition=node['combination'],
                      boardBefore=base['quality']['metrics'],boardAfter=copy['quality']['metrics'])
    else:
        require(len(snap['graph']['filters'])==8,'FILTERS')
        preview('CH7到CH0滤波电容改为15nF',0,'UNSUPPORTED')
        preview('CH8电容改为15nF',0,'UNSUPPORTED')
        preview('CH1电容改为15',0,'NEEDS_INPUT')
        pre=preview('把 CH0 到 CH3 的滤波电容改为 15 nF',0)
        first=apply(pre,0)
        save(folder,first)
        require(len(pre['plan']['steps'])==4 and
                [r['nominal'] for r in first['graph']['filters']]==['15n']*4+['10n']*4,'RANGE')
        second=apply(preview('CH7 电容换成 0603B103K500NT',1),1)
        save(folder,second)
        require(second['graph']['filters'][7]['supplier']=='C57112','MPN')
        copy=candidate('optimize',second)
        final=c.docs(folder/copy['file'])
        c.audit(folder/copy['file'],original)
        require(eng.inspect(final,ask['parameters']['id'])['filters']==second['graph']['filters'],'FILTER_DRIFT')
        undo=send('undo','ROLLED_BACK',version=2)
        require(undo['archive']==first['archive'],'UNDO')
        result.update(filters=second['graph']['filters'],nativeSample=copy['file'])
    result.update(status='OFFLINE_PASS')
    (folder/'report.json').write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
    print(kind,'OFFLINE_PASS',len(trace),'operations',folder,flush=True)

if __name__=='__main__':
    jobs=sys.argv[1:] or ['rc','bus','node','adc']
    require(all(k in ('rc','bus','node','adc') for k in jobs),'CASE')
    root=ROOT/'results'/('S15_'+secrets.token_hex(4))
    for k in jobs:run(k,root/k)
