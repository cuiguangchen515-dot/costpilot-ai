"""Only the dispatcher can move from observed user parameters to a generated project."""
import json
import math
import re
from time import monotonic
from threading import RLock
import core_tools as core
from source import inspect
from providers import Provider, Failure, TOOLS, parse_response

def canonical(q):
    return json.dumps(q,sort_keys=True,allow_nan=False,separators=(',',':'))

def malformed(q,action):
    if type(q)!=dict:return True
    props=core.schema(action)['properties']
    for k,v in q.items():
        if k not in props:return True
        p=props[k]
        if p['type']=='string':
            if type(v)!=str or v not in p['enum']:return True
        elif type(v) not in (int,float) or abs(v)>1e9 or not math.isfinite(v):return True
        elif p['type']=='integer' and type(v)!=int:return True
        elif 'enum' in p and v not in p['enum']:return True
        elif v<p.get('minimum',v) or v>p.get('maximum',v):return True
    return False

class Dispatcher:
    def __init__(self,out,prices=None):
        self.out=out
        self.prices=prices
        self._turns=()
        self._permit=None
        self._lock=RLock()
        self.trace=[]

    def user(self,text):
        with self._lock:
            self._permit=None
            if type(text)!=str or not text.strip() or len(text)>2000 or len(self._turns)>=12:
                raise ValueError('USER_INPUT')
            if re.search(r'(?i)sk-[a-z0-9_-]{6,}|authorization|api[ _-]?key|bearer\s',text):
                raise ValueError('SECRET_LIKE')
            self._turns+=(text,)

    def _record(self,name,r):
        self.trace.append(dict(tool=name,status=r['status']))
        return r

    def _check(self,q,action):
        stop,facts,spans=inspect(self._turns,action)
        if stop:return stop
        if facts.get('layers') not in (None,4,6) or not 1<=facts.get('count',1)<=9999:
            if action=='cost_tiers':return core.result('QUOTE_INCOMPLETE',reason='NO_QUOTED_PROFILE',rows=[])
            return core.unsupported('NO_QUALIFIED_NATIVE_PROFILE')
        if malformed(q,action):return core.result('INVALID_SCHEMA')
        if 'id' not in q:return core.result('INVALID_SCHEMA',reason='MODEL_OMISSION')
        n=facts['id']
        keys=set(core.CATALOG[n][0])
        if action=='cost_tiers':
            if n not in core.SIMPLE:return core.result('QUOTE_INCOMPLETE',reason='NO_COST_TIERS',rows=[])
            scope=core.validate({k:v for k,v in facts.items() if k!='count'})
            if scope['status']=='UNSUPPORTED':
                return core.result('QUOTE_INCOMPLETE',reason='NO_QUOTED_PROFILE',rows=[])
            keys.add('count')
        if q['id']!=n:return core.missing(['id'])
        if set(q)-keys:return core.result('INVALID_SCHEMA',reason='EXTRA_FIELD')
        unproven=sorted(k for k in keys if k not in facts or (k in q and q[k]!=facts[k]))
        if unproven:
            return dict(core.missing(unproven),evidence=spans,observed=facts)
        if keys-set(q):return core.result('INVALID_SCHEMA',reason='MODEL_OMISSION')
        if action=='cost_tiers':r=core.cost_tiers(q,self.prices)
        else:r=core.validate(q)
        return dict(r,evidence=spans)

    def validate(self,q):
        with self._lock:
            self._permit=None
            r=self._check(q,'validate')
            if r['status']=='VALID':
                self._permit=(self._turns,canonical(q),canonical(r))
            return self._record('validate',r)

    def generate(self,q):
        with self._lock:
            permit,self._permit=self._permit,None
            if permit and permit[0]==self._turns and not malformed(q,'generate') and permit[1]==canonical(q):
                verified=json.loads(permit[2])
                r=core._write_validated(verified['parameters'],self.out,verified)
                r['evidence']=verified['evidence']
            else:r=core.result('BLOCKED',reason='VALIDATION_REQUIRED')
            return self._record('generate',r)

    def dispatch(self,action,tool,q):
        with self._lock:
            self._permit=None
            if action not in TOOLS:return core.result('INVALID_SCHEMA')
            if action=='list_circuits':
                if tool!=action or q!={}:return core.result('INVALID_SCHEMA')
                return self._record(tool,core.list_circuits())
            if tool in ('UNSUPPORTED','NEEDS_INPUT'):
                stop,facts,spans=inspect(self._turns,action)
                if stop:return stop
                if tool=='UNSUPPORTED':
                    if action=='cost_tiers':return core.result('QUOTE_INCOMPLETE',reason='NO_QUOTE',rows=[])
                    return core.unsupported('MODEL_DECLINED')
                required=set(core.CATALOG[facts['id']][0])
                if action=='cost_tiers':
                    if facts['id'] not in core.SIMPLE:
                        return core.result('QUOTE_INCOMPLETE',reason='NO_COST_TIERS',rows=[])
                    required.add('count')
                absent=sorted(required-set(facts))
                if not absent:return core.result('INVALID_SCHEMA',reason='UNEXPECTED_QUESTION')
                return dict(core.missing(absent),evidence=spans,observed=facts)
            if tool!=action and (action,tool)!=('generate','validate'):
                return core.result('INVALID_SCHEMA',reason='WRONG_ACTION')
            if action=='cost_tiers':return self._record(tool,self._check(q,action))
            r=self.validate(q)
            if r['status']=='VALID' and action=='generate':
                if tool=='validate':
                    self._permit=None
                    return core.result('INVALID_SCHEMA',reason='EXPECTED_GENERATE')
                return self.generate(q)
            if action=='validate':self._permit=None
            return r

    def ask(self,provider:Provider,text,action='generate'):
        with self._lock:
            self.user(text)
            self.trace=[]
            attempts=[];code=''
            for i in range(3):
                start=monotonic()
                record={'attempt':i+1}
                attempts.append(record)
                try:
                    raw=provider.complete(json.dumps(self._turns,ensure_ascii=False),action,code)
                except Failure as e:
                    err=str(e)
                    record['code']=err if re.fullmatch('NOT_CONFIGURED|CONFIG_INVALID|HTTP_[0-9]{3}|NETWORK_ERROR|TIMEOUT|RESPONSE_TOO_LARGE|SECRET_IN_(PROMPT|RESPONSE)',err) else 'PROVIDER_ERROR'
                    r=core.result('PROVIDER_ERROR')
                    break
                finally:record['ms']=round((monotonic()-start)*1000)
                usage=raw.get('usage') if type(raw)==dict else None
                if type(usage)==dict:
                    record['usage']={k:v for k,v in usage.items() if k in
                        ('prompt_tokens','completion_tokens','total_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens')
                        and type(v)==int and 0<=v<=10**9}
                try:tool,q=parse_response(raw)
                except (TypeError,KeyError,ValueError,AttributeError,RecursionError,IndexError):
                    r=core.result('INVALID_SCHEMA',reason='MALFORMED_RESPONSE')
                else:
                    record['tool']=tool
                    r=self.dispatch(action,tool,q)
                code=record['code']=r.get('reason',r['status']) if r['status']=='INVALID_SCHEMA' else r['status']
                if r['status']!='INVALID_SCHEMA':break
            else:r=core.result('SCHEMA_ERROR',reason='RETRY_LIMIT')
            return dict(r,attempts=attempts,trace=self.trace)
