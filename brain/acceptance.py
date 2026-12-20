"""Reproducible CLI benchmark. No UI, credential files, application log scraping or directory uploads."""
import hashlib
import io
import json
import re
import socket
import unittest
import zipfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from core_tools import HERE, list_circuits
from dispatcher import Dispatcher
from providers import Mock, DeepSeek, reply, strict

DIGEST='6b25ae28f41508432bf98e7bb5252fde5f87ae28cb9cf54d8f6dd853f1c16c4d'
def digest(data):
    return hashlib.sha256(data).hexdigest()

def data(name):
    return strict((HERE/name).read_bytes())

def check_case(case,r):
    if r['status']!=case['status'] or r['release'] is not False:return False
    if r['status']=='GENERATED':
        return (r.get('parameters')==case['parameters'] and set(r['evidence'])==set(case['parameters'])
            and r['trace'][-2:]==[dict(tool='validate',status='VALID'),dict(tool='generate',status='GENERATED')]
            and r['nativeDRC']=='NOT_RUN')
    if 'file' in r or any(t['tool']=='generate' for t in r['trace']):return False
    if r['status']=='NEEDS_INPUT':
        return sorted(case['missing'])==sorted(r['missing']) and bool(r.get('question'))
    return r['status']=='UNSUPPORTED'

def cost(attempts,rates):
    # Only compute an estimate with explicit local per-million-token rates.
    keys=('prompt_cache_hit_tokens','prompt_cache_miss_tokens','completion_tokens')
    if not rates or not attempts:return None
    if set(rates)!=set(keys) or any(not re.fullmatch(r'\d{1,6}(?:\.\d{1,8})?',str(v)) for v in rates.values()):
        raise ValueError('INVALID_RATES')
    total=Decimal(0)
    for a in attempts:
        u=a.get('usage',{})
        if not set(keys)<=set(u) or u[keys[0]]+u[keys[1]]!=u.get('prompt_tokens'):return None
        total+=sum(Decimal(str(rates[k]))*u[k] for k in keys)
    return str(total/1000000)

class TestResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.names=[]
    def startTest(self,test):
        super().startTest(test)
        self.names.append(test.id().split('.')[-1])

def regress():
    suite=unittest.defaultTestLoader.discover(str(HERE/'tests'))
    r=TestResult()
    suite.run(r)
    return dict(run=r.testsRun,passed=r.wasSuccessful() and r.testsRun>=23 and not r.skipped,
                tests=r.names,failed=[x.id().split('.')[-1] for x,_ in r.errors+r.failures])

def quote_probes(out):
    text=data('demands.json')[0]['text']+'3套'
    r=Dispatcher(out).ask(Mock(),text,'cost_tiers')
    p={a['supplier']:['1.00','2.00'] for v in r['rows'] for a in v['items']}
    t=Dispatcher(out,{'prices':p,'source':'SYNTHETIC_TEST'}).ask(Mock(),text,'cost_tiers')
    b=Dispatcher(out).ask(Mock(),data('demands.json')[3]['text'],'cost_tiers')
    return dict(synthetic=True,description='仅核算术，假定每个物料的 A/B 单价分别为 1 和 2 元。',noPrice=r,priced=t,outside=b)

def write_report(out,report,projects):
    path=out.with_suffix('.zip')
    raw=(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
    files={'report.json':raw}
    for name,sha in projects.items():
        if not re.fullmatch(r'CPAI1_[A-Z0-9]+_[a-f0-9]{10}\.epro2',name):raise ValueError('NAME')
        p=out/name
        if p.is_symlink():raise ValueError('LINK')
        content=p.read_bytes()
        if digest(content)!=sha:raise ValueError('CHANGED')
        files[name]=content
    files['SHA256SUMS.txt']=''.join(digest(body)+'  '+n+'\n' for n,body in files.items()).encode()
    for n in ('report.json','SHA256SUMS.txt'):
        with (out/n).open('xb') as f:f.write(files[n])
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',8) as z:
        for n,body in files.items():z.writestr(n,body)
    with zipfile.ZipFile(buf) as z:
        if z.testzip() or set(z.namelist())!=set(files):raise ValueError('ZIP')
    with path.open('xb') as f:f.write(buf.getvalue())
    print(path.name,digest(buf.getvalue()))

def run(out,live=False,rates=None):
    if digest((HERE/'demands.json').read_bytes())!=DIGEST:raise ValueError('CASES_CHANGED')
    if out.exists() or out.with_suffix('.zip').exists():raise FileExistsError()
    provider=DeepSeek() if live else Mock()
    model=provider.model
    if live and rates is not None:cost([{}],rates)
    cases=data('demands.json')
    fixtures=None if live else data('fixtures.json')
    out.mkdir(parents=True)
    records=[];projects={}
    with nullcontext() if live else patch.object(socket.socket,'connect',side_effect=AssertionError('OFFLINE')):
        report=dict(version='AI-01',release=False,provider=provider.name,model=model,
            casesSHA256=DIGEST,mode='LIVE' if live else 'OFFLINE_SCRIPTED',catalog=list_circuits(),
            nativeDRC='NOT_RUN',physical='OUT_OF_SCOPE',S813='BLOCKED',results=records)
        if not live:
            report['regression']=regress()
            report['quoteChecks']=quote_probes(out)
        for i,c in enumerate(cases):
            backend=provider if live else Mock(*[reply(*fixtures[i]) for _ in range(3)])
            r=Dispatcher(out).ask(backend,c['text'])
            ok=check_case(c,r)
            if r.get('file'):projects[r['file']]=r['sha256']
            records.append(dict(case=c['case'],passed=ok,result=r,
                                estimatedCNY=cost(r['attempts'],rates) if live else None))
            if r['status']=='PROVIDER_ERROR':break
        passed=sum(x['passed'] for x in records)
        complete=passed==10 and len(projects)==5 and (live or report['regression']['passed'])
        report.update(passed=passed,generated=len(projects),notRun=10-len(records),
                      decision=('LIVE_CALLS_MATCH_PENDING_DRC' if live else 'MOCK_MATCH') if complete else 'BLOCKED')
        print(report['decision'],str(passed)+'/10',len(projects),'projects','release=false')
        if not live:print('regression',report['regression']['run'],report['regression']['passed'])
        write_report(out,report,projects)
    return complete
