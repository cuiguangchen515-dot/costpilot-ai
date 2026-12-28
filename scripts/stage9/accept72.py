"""Offline dispatcher tests. DeepSeek calls are replaced at the transport boundary."""
import json
import sys
import base64
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(Path(__file__).resolve().parent)]
import dialog72 as d
import studio
import providers


def rpc(**data):
    r=studio.handle_reopen(json.dumps(dict(op='dialog72',**data)).encode())
    assert r['release'] is False
    return r


def context(p=None,f='CP66'):
    return dict(family=f,boards=p['quote']['boards'] if p else 100,before=p['archive'] if p else None)


def plan(c,t,prior=None,live=False):
    return rpc(**c,action='preview',text=t,prior=prior,provider='deepseek' if live else 'local',consent=live)


def confirm(c,r):
    return rpc(**c,action='confirm',ticket=r['ticket'])


def blocked(r,why):
    assert r=={'status':'BLOCKED','reason':why,'release':False},(r.get('reason'),why)


def generated(c,r):
    assert r['status']=='PREVIEW' and 'project' not in r,r.get('reason')
    response=confirm(c,r)
    assert response['status']=='GENERATED',response.get('reason')
    assert response['receipt']['dialog72']==r['info']
    assert response['receipt']['sha256']==response['project']['sha256']
    blocked(confirm(c,r),'STALE')
    return response


def transport(c):
    original=studio.enabled,d.DeepSeek
    calls=[]
    answer=providers.reply('propose_change',dict(variant='2L',boards=100))
    class Offline:
        def complete_tools(self,text,prompt,tools):
            calls.append((json.loads(text),tools))
            if isinstance(answer,Exception):raise answer
            return answer
    try:
        d.DeepSeek=Offline
        studio.enabled=lambda:False
        blocked(plan(c,'换成另一种',live=True),'LIVE_DISABLED')
        studio.enabled=lambda:True
        blocked(rpc(**c,action='preview',text='双层板',prior=None,provider='deepseek',consent=False),'PROVIDER')
        blocked(plan(c,'双层板，另加电机',live=True),'UNSUPPORTED')
        assert not calls
        ok=plan(c,'换成另一种',live=True)
        assert ok['info']['turns'][0]['provider']=='deepseek'
        assert calls[0][0]==dict(family='CP66',variant='4L',boards=100,text='换成另一种')
        assert [a['function']['name'] for a in calls[0][1]]==['propose_change']
        generated(c,ok)
        assert len(calls)==1
        good=deepcopy(answer)
        twice=deepcopy(good)
        twice['choices'][0]['message']['tool_calls']*=2
        dup=deepcopy(good)
        dup['choices'][0]['message']['tool_calls'][0]['function']['arguments']='{"boards":50,"boards":100,"variant":"2L"}'
        faults=[(providers.reply('propose_change',dict(variant='4L',boards=100)),'MODEL_MISMATCH'),
                (providers.reply('propose_change',dict(variant='2L',boards=200)),'MODEL_MISMATCH'),
                (providers.reply('propose_change',dict(variant='2L',boards=True)),'MODEL_RESPONSE'),
                (providers.reply('propose_change',dict(variant='2L',boards=100,release=True)),'MODEL_RESPONSE'),
                (providers.reply('generate',{}),'MODEL_RESPONSE'),(twice,'MODEL_RESPONSE'),(dup,'MODEL_RESPONSE'),
                ({'choices':[]},'MODEL_RESPONSE'),(providers.Failure('TIMEOUT'),'TIMEOUT'),
                (providers.Failure('NETWORK_ERROR'),'NETWORK_ERROR'),(providers.Failure('HTTP_401'),'MODEL_FAILED')]
        for answer,why in faults:
            blocked(plan(c,'换成另一种',live=True),why)
        assert len(calls)==1+len(faults)
        print('S70 MATCH | simulated DeepSeek tool contract, 11 faults and authorization controls | live calls 0')
    finally:
        studio.enabled,d.DeepSeek=original


def tests(dest=None):
    assert d.parse('CP66','请帮我生成200套四层板',None)==('4L',200)
    assert d.parse('CP66','四层板 200 套',None)==('4L',200)
    assert d.parse('CP66','把双层板改成四层板','2L')==('4L',None)
    assert d.parse('CP60','从两倍改成三倍','G2')==('G3',None)
    assert d.parse('CP66','不对，还是改回双层板','4L')==('2L',None)
    c=context()
    blocked(plan(c,'把双层板改成四层板'),'WRONG_BASE')
    blocked(plan(c,'1 00套'),'TEXT')
    for t,reason in [('改成六层','UNSUPPORTED'),('不要四层板','UNSUPPORTED'),('改成4层，自动下单','UNSUPPORTED'),
                     ('双层板，四层板','CONFLICT'),('1套，2套','CONFLICT'),('0套','COUNT'),('10001套','COUNT'),
                     ('换成另一种','NEED_BASE'),('.5套','UNSUPPORTED'),('','TEXT'),('改为ADC','UNSUPPORTED')]:
        blocked(plan(c,t),reason)
    blocked(plan(dict(c,boards=True),'四层板'),'COUNT')
    blocked(plan(dict(c,before='bad'),'四层板'),'ARCHIVE')
    blocked(plan(dict(c,extra=1),'双层板'),'FIELDS')
    blocked(confirm(c,plan(c,'200套')),'NEED_TARGET')
    q=plan(c,'先做100套')
    assert q['status']=='NEEDS_INPUT' and q['boards']==100
    a=plan(c,'做一块双层板',q['ticket'])
    blocked(confirm(c,q),'STALE')
    one=generated(c,a)
    c1=context(one['project'])
    old=plan(c1,'改成四层板')
    b=plan(c1,'套数改为200套',old['ticket'])
    blocked(confirm(c1,old),'STALE')
    two=generated(c1,b)
    c2=context(two['project'])
    change=plan(c2,'改成100套')
    three=generated(c2,change)
    c3=context(three['project'])
    assert c2['before']==c3['before'] and c2['boards']==200 and c3['boards']==100
    assert a['info']['variant']=='2L' and b['info']['variant']=='4L'
    assert [k['info']['referenceUSD10000'] for k in [a,b,change]]==[336600,599600,336600]
    blocked(plan(c3,'改成四层板'),'NO_CHANGE')
    temp=plan(c3,'换成另一种')
    assert rpc(action='cancel',ticket=temp['ticket'])['status']=='CANCELLED'
    blocked(confirm(c3,temp),'STALE')
    blocked(confirm(c2,plan(c3,'双层板')),'STALE')
    blocked(confirm(c1,plan(c3,'双层板')),'STALE')
    expired=plan(c3,'两层板')
    k=expired['ticket']
    d.PENDING[k]=(0,d.PENDING[k][1])
    blocked(confirm(c3,expired),'STALE')
    bad=plan(c3,'双层板')
    blocked(plan(c3,'改回六层板',bad['ticket']),'UNSUPPORTED')
    blocked(confirm(c3,bad),'STALE')
    t=None
    for n in range(8):t=plan(c,str(n+1)+'套',t)['ticket']
    blocked(plan(c,'双层板',t),'TURN_LIMIT')
    print('S71 MATCH | clarify, refine, confirm, reprice, cancel, stale, expiry and replay guards',flush=True)
    for family,first,second,start,end in [('CP63','生成ADC采样板','PA2改为状态灯','ADC','LED'),
                                         ('CP60','增益改成两倍','改为三倍','G2','G3')]:
        init=context(None,family)
        primary=generated(init,plan(init,first))['project']
        before=context(primary,family)
        assert primary['variant']==start
        if family=='CP63':
            blocked(plan(before,'PA2 同时接 ADC 和 LED'),'PIN_CONFLICT_3')
            blocked(plan(before,'PC4 接 LED'),'PIN_CONFLICT_7')
        nextplan=plan(before,second)
        after=generated(before,nextplan)['project']
        assert after['variant']==end and after['sha256']!=primary['sha256']
        if family=='CP63':
            assert set(nextplan['info']['added'])=={'D1','R3'} and nextplan['info']['removed']==['J5']
        else:assert nextplan['info']['changed']==['R3'] and primary['geometry']==after['geometry']
    transport(c3)
    if dest:
        dest.mkdir(exist_ok=True,parents=True)
        for name,res in [('two',one),('four',two),('quantity',three)]:
            (dest/(name+'.epro2')).write_bytes(base64.b64decode(res['project']['archive']))
            (dest/(name+'.json')).write_bytes(json.dumps(res['receipt'],indent=2).encode())
        (dest/'fixture72.json').write_bytes(json.dumps([q,a,one,old,b,two,change,three]).encode())
    print('S72 MATCH | CP66/CP63/CP60, pin conflicts, quantity preserves original bytes | release=false')


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else None)
