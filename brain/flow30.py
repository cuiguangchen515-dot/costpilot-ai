"""S30. Validate the complete instruction, preview, then issue one immutable revision."""
from copy import deepcopy
import json
import re
import secrets
import threading
import time
import unicodedata
import bank28 as bank
from core_tools import check,result
from providers import DeepSeek,strict

LOCK=threading.Lock()
PENDING={}
DEPTH={'一':1,'二':2,'两':2,'1':1,'2':2}
UNITS={'C859094':120,'C57112':180,'C2170129':360,'UNBOUND':1200}  # fictional 1/10000 CNY
TOOLS=[dict(type='function',function=dict(name='bank_plan',description='Return all lanes in channel order',
       parameters={'type':'object','required':['lanes'],'additionalProperties':False,'properties':{
           'lanes':{'type':'array','minItems':2,'maxItems':4,'description':'Ordered pairs [depth, capacitor nF]',
                    'items':{'type':'array','minItems':2,'maxItems':2,'items':{'type':'integer'}}}}}))]


def interpret(text,before):
    check(type(text)==str and 1<=len(text)<=320,'INPUT')
    s=re.sub(r'\s+','',unicodedata.normalize('NFKC',text)).upper().rstrip('。.')
    s=s.replace('通道','CH').replace('阶','级').replace('纳法','NF')
    chunks=re.split('[,、;]',s)
    if not before:
        m=re.fullmatch(r'(?:设计|做|生成)?([234两二三四])路RC低通(?:滤波器|板)?',chunks.pop(0))
        check(m and chunks and re.fullmatch(r'(?:每级)?(?:电阻)?10K(?:Ω|OHM|欧)?',chunks.pop(0)),'NEED_SPEC')
        n=int(m[1].translate(str.maketrans('两二三四','2234')))
        out=[None]*n
    else:
        out=deepcopy(bank.validate(before))
    used=set()
    for line in chunks:
        m=re.fullmatch(r'(?:把|将)?CH([1-4])(?:的)?(?:电容)?(?:改为|改成|换成|设为|调整为)?(?:([一二两12])级)?(?:每级)?(?:电容)?(?:(10|15)NF)?',line)
        check(m and (m[2] or m[3]),'UNSUPPORTED_TEXT')
        i=int(m[1])-1
        check(i<len(out) and i not in used,'CHANNEL_CONFLICT')
        used.add(i)
        check(before or (m[2] and m[3]),'NEED_SPEC')
        out[i]=[DEPTH[m[2]] if m[2] else before[i][0],int(m[3]) if m[3] else before[i][1]]
    check(all(out),'NEED_SPEC')
    check(out!=before,'NO_CHANGE')
    return bank.validate(out)


def infer(text,before):
    instruction=('仅调用一次 bank_plan。每路等值无缓冲 RC，电阻固定 10k。按 CH1 开始依次返回全部通道，'
                 '每项为 [级数1或2,每级电容10或15纳法]。保留未指定的旧值。旧版 '+json.dumps(before))
    answer=DeepSeek().complete_tools(text,instruction,TOOLS)
    choice,=answer['choices']
    check(choice.get('finish_reason') in ('tool_calls','stop'),'MODEL_STOP')
    call,=choice['message']['tool_calls']
    f=call['function']
    check(call['type']=='function' and f['name']=='bank_plan' and type(f['arguments'])==str,'MODEL_TOOL')
    args=strict(f['arguments'])
    check(type(args)==dict and set(args)=={'lanes'},'MODEL_FIELDS')
    return bank.validate(args['lanes'])


def price(rows,count):
    check(type(count)==int and 1<=count<=10000,'COUNT')
    lines={}
    for r in rows:
        k=r['supplier']
        line=lines.setdefault(k,dict(model=r['model'],unit=UNITS[k],refs=[],qty=0,subtotal=0))
        check(line['model']==r['model'],'SKU_CONFLICT')
        line['refs'].append(r['ref'])
        line['qty']+=count
        line['subtotal']+=count*line['unit']
    return dict(source='DEMO30',boards=count,lines=lines,total=sum(v['subtotal'] for v in lines.values()),
                unit='0.0001 CNY',status='INCOMPLETE',verifiedSavingsCNY=None,allowPurchase=False)


def respond(obj):
    from studio import fail,enabled
    try:
        if obj['op']=='bank30_import':
            check(set(obj)=={'op','archive'},'FIELDS')
            return result('IMPORTED',project=bank.recover(obj['archive']))
        if 'ticket' in obj:
            check(set(obj)=={'op','ticket'} and type(obj['ticket'])==str,'FIELDS')
            with LOCK:
                item=PENDING.pop(obj['ticket'],None)
            check(item and item[0]>time.monotonic(),'STALE')
            return result('GENERATED',project=bank.generate(item[1]))
        if 'count' in obj:
            check(set(obj)=={'op','before','spec','count'},'FIELDS')
            now,old=obj['spec'],obj['before']
            def cost(spec):return price(bank.generate(spec)['rows'],obj['count'])
            current=cost(now)
            prev=None if old is None else cost(old)
            return result('REPRICED',current=current,previous=prev,delta=current['total']-prev['total'] if prev else None)
        check(set(obj)=={'op','text','before','provider','consent'},'FIELDS')
        old,text,mode=obj['before'],obj['text'],obj['provider']
        if old is not None:bank.validate(old)
        spec=interpret(text,old)
        if mode=='deepseek':
            check(obj['consent'] is True and enabled(),'LIVE_DISABLED')
            try:prediction=infer(text,old)
            except Exception:return fail('MODEL_RESPONSE')
            check(prediction==spec,'MODEL_MISMATCH')
        else:
            check(mode=='local' and obj['consent'] is False,'PROVIDER')
        tk=secrets.token_hex(24)
        with LOCK:
            for k in list(PENDING):
                if PENDING[k][0]<=time.monotonic():del PENDING[k]
            if len(PENDING)>=64:del PENDING[next(iter(PENDING))]
            PENDING[tk]=(time.monotonic()+900,spec)
        return result('PREVIEW',provider=mode,ticket=tk,spec=spec,hz=[bank.frequency(*v) for v in spec],
                      parts=len(bank.netlist(spec)))
    except Exception as exc:
        if obj.get('op')=='bank30_import':return fail('UNSUPPORTED_IMPORT')
        return fail(str(exc) if str(exc) in ('LIVE_DISABLED','MODEL_MISMATCH','NO_CHANGE','NEED_SPEC','STALE',
            'UNSUPPORTED_TEXT','CHANNEL_CONFLICT','COUNT') else 'INVALID_BANK')
