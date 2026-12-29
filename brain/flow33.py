"""Evidence-bound, one-shot mixed-board edits. No user price data or EDA file goes to the model."""
import json,re,secrets,time,threading,unicodedata
from core_tools import check,result
from providers import DeepSeek,strict
import mixed31 as m
import market32 as market
from catalog37 import carry

PREVIEWS={}
LOCK=threading.Lock()
TOOLS=[dict(type='function',function=dict(name='mixed_plan',description='所有通道和10k电阻系列',
       parameters={'type':'object','additionalProperties':False,'required':['lanes','family'],
        'properties':{'lanes':{'type':'string','pattern':'^[FTVL]{2,4}$'},
                      'family':{'type':'string','enum':['Y','U','H','F']}}}))]
ALIASES={'低通一级':'F','一级低通':'F','低通1级':'F','1级低通':'F','低通两级':'T','两级低通':'T',
         '二级低通':'T','低通二级':'T','低通2级':'T','2级低通':'T','二分压':'V','分压一半':'V','电压减半':'V',
         '红灯指示':'L','红色指示灯':'L','红灯':'L','红色LED':'L'}
FAMILIES={'风华高科':'H','风华':'H','富捷':'F','FH':'H','FOJAN':'F','国巨':'Y','厚声':'U','YAGEO':'Y','UNI-ROYAL':'U'}


def interpret(text,old):
    check(type(text)==str and 1<=len(text)<=240,'INPUT')
    s=re.sub(r'\s+','',unicodedata.normalize('NFKC',text)).upper().rstrip('.。')
    chunks=re.split(r'[,;、]',s.replace('通道','CH'))
    if old is None:
        a=re.fullmatch(r'(?:做|设计|生成)?3\.3V([234两二三四])路混合板',chunks.pop(0))
        check(a,'NEED_SPEC')
        lanes=['']*int(a[1].translate(str.maketrans('两二三四','2234')))
        family=''
    else:
        m.validate(old)
        lanes=list(old['lanes'])
        family=old['family']
    edited=set()
    for chunk in chunks:
        a=re.fullmatch(r'(?:把|将)?CH([1-4])(?:改为|改成|换成|设为)?(.+)',chunk)
        if a:
            i=int(a[1])-1
            check(i<len(lanes) and i not in edited,'DUPLICATE_OR_RANGE')
            check(a[2] in ALIASES,'UNSUPPORTED_TEXT')
            lanes[i]=ALIASES[a[2]]
        else:
            a=re.fullmatch(r'(?:把|将)?10K(?:Ω)?电阻(?:全部)?(?:改用|改为|换成|选用|用)(.+)',chunk)
            check(a and a[1] in FAMILIES and 'family' not in edited,'UNSUPPORTED_TEXT')
            i='family'
            family=FAMILIES[a[1]]
        edited.add(i)
    check(all(lanes) and family,'NEED_SPEC')
    spec=m.validate(carry(old,dict(lanes=''.join(lanes),family=family)))
    check(spec!=old,'NO_CHANGE')
    return spec


def infer(text,old):
    instruction=('只调用一次 mixed_plan，返回完整电路。lanes 为 CH1 开始的字母串，F 一级低通，T 两级低通，'
                 'V 二分压，L 红灯指示。family 为10k电阻型号族，Y 国巨或 YAGEO，U 厚声或 UNI-ROYAL，H 风华高科，F 富捷。'
                 '不改变未提及的值。旧电路 '+json.dumps({k:old[k] for k in ('lanes','family')} if old else None))
    data=DeepSeek().complete_tools(text,instruction,TOOLS)
    choice,=data['choices']
    check(choice.get('finish_reason') in ('stop','tool_calls'),'STOP')
    call,=choice['message']['tool_calls']
    f=call['function']
    check(call['type']=='function' and f['name']=='mixed_plan' and type(f['arguments'])==str,'TOOL')
    raw=strict(f['arguments'])
    check(type(raw) is dict and set(raw)=={'lanes','family'},'TOOL')
    return m.validate(carry(old,raw))


def respond(body):
    from studio import enabled,fail
    try:
        if body['op']=='mix33_import':
            check(set(body)=={'op','archive'},'FIELDS')
            return result('IMPORTED',project=m.recover(body['archive']))
        if body=={'op':'mix33','sample':'FFL'}:
            spec=dict(lanes='FFL',family='F',header=m.header40.CODE,limit='C286581')
            project=m.generate(spec)
            check(m.recover(project['archive'])==project,'SAMPLE')
            return result('GENERATED',project=project,provider='local')
        if 'ticket' in body:
            check(set(body)=={'op','ticket'} and type(body['ticket'])==str,'FIELDS')
            with LOCK:item=PREVIEWS.pop(body['ticket'],None)
            check(item and item[0]>time.monotonic(),'STALE')
            return result('GENERATED',project=m.generate(item[1]),provider=item[2])
        old=body['before']
        if old is not None:m.validate(old)
        if 'count' in body:
            check(set(body)=={'op','count','spec','before','book'},'FIELDS')
            try:
                if type(body['book'])==str:
                    body['book']=strict(body['book'])
                    check(type(body['book'])==dict,'BOOK')
                market.book(body['book'])
            except Exception:return fail('BAD_QUOTE')
            now=m.generate(body['spec'])
            before=m.generate(old) if old else None
            return result('REPRICED',quote=market.compare(now,before,body['count'],body['book']))
        check(set(body)=={'op','text','before','provider','consent'},'FIELDS')
        text,mode=body['text'],body['provider']
        spec=interpret(text,old)
        if mode=='deepseek':
            check(body['consent'] is True and enabled(),'LIVE_DISABLED')
            try:prediction=infer(text,old)
            except Exception:return fail('MODEL_RESPONSE')
            check(prediction==spec,'MODEL_MISMATCH')
        else:check(mode=='local' and body['consent'] is False,'PROVIDER')
        tk=secrets.token_hex(24)
        with LOCK:
            now=time.monotonic()
            for k in list(PREVIEWS):
                if PREVIEWS[k][0]<=now:del PREVIEWS[k]
            if len(PREVIEWS)>=64:del PREVIEWS[next(iter(PREVIEWS))]
            PREVIEWS[tk]=(now+900,spec,mode)
        return result('PREVIEW',ticket=tk,spec=spec,provider=mode,parts=len(m.contract(spec)[0])//2)
    except Exception as exc:
        if body.get('op')=='mix33_import':return fail('UNSUPPORTED_IMPORT')
        return fail(str(exc) if str(exc) in ('LIVE_DISABLED','MODEL_MISMATCH','NEED_SPEC','UNSUPPORTED_TEXT',
                   'NO_CHANGE','DUPLICATE_OR_RANGE','STALE','FAMILY','COUNT') else 'INVALID_MIX')
