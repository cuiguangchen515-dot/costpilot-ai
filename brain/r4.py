"""Compare native DRC before and after one rebuild, only on a disposable BUS6 copy."""
import json
import hashlib
from pathlib import Path
from native99 import ROOT,cli,need,discover,session,reference,fields,project,read,Stop,REFS,parse
from bus6r2 import source_state
from precision99 import source_precision, snapshot_key

NAME='CP99_R4_BUS6'
UID='5f37feba27a2288f'
COPY='3ed310bbda8f70853b7741fb1d8f25496ef47be12440da57768eebeea7c4ef4f'
HASH={'read99r4.js':'3acc42d6911f8a1ab7b1ed9c2dda682c083ee9a62590e677e25302271d0173be',
      'repour99.js':'0cee6bcc5e4702eb4b278c09923a353b7e6c53ed9a9b75aec0c1dd8bb33a83c4'}
SPEC=[[1,'GND'],[2,'GND'],[15,'GND'],[17,'VCC'],[18,'GND']]
HINTS={'connectivity','gap','short','netlist','via','pad','VCC','GND','width','outline','pour'}


def coverage(data):
    if data is None:
        return None
    need(type(data) is list and all(type(row) is list and len(row)==3 and
         type(row[0]) is int and type(row[2]) is int and 0<=row[2]<1000000 for row in data),'POUR_SHAPE')
    need([row[:2] for row in data]==SPEC,'POUR_MAP')
    return {str(l):count for l,_,count in data}


def result(raw):
    passed,groups=raw['passed'],raw['groups']
    need(type(passed) is bool and type(groups) is int and groups>=0,'DRC_SHAPE')
    hints=raw.get('hints') or {}
    need(type(hints) is dict and all(k in HINTS and type(n) is int and 0<=n<=groups
                                    for k,n in hints.items()),'HINTS')
    return dict(passed=passed,groups=groups,hintGroups=hints,
                verdict='PASS' if passed and groups==0 else 'FAIL' if not passed else 'CONFLICT')


def run(exe,request=cli):
    r=dict(version='S9.9-R4',case=NAME,status='BLOCKED',release=False,originalSha256=REFS['BUS6'],
           copySha256=COPY,repour='NOT_RUN',stage='KIT',folder='NOT_RUN',strict='NOT_RUN')
    try:
        need(hashlib.sha256(read(ROOT/'refs99'/(NAME+'.epro2'))).hexdigest()==COPY,'COPY_HASH')
        src=project(reference('BUS6'))
        ref=fields(src)
        profile=fields(dict(src,vias=[[*v[:3],20.4,33.8] for v in src['vias']]))
        exe=discover(exe)
        r['stage']='DOCTOR'
        dd=request(exe,['doctor'])
        need(dd.get('connected') is True and dd.get('versionMatch') is True,'VERSION')
        sid=session(request(exe,['session','list']),NAME,None)
        key=None
        baseline=None

        def invoke(action):
            script=Path(__file__).with_name(action)
            need(hashlib.sha256(read(script).replace(b'\r\n',b'\n')).hexdigest()==HASH[action],'SCRIPT')
            opts=dict(name=NAME,uid=UID,key=key,drc=True)
            return request(exe,['invoke','--session',sid,'--code-file',str(script),'--args',
                                json.dumps(opts,separators=(',',':')),'--timeout','90000'])

        def check(label):
            nonlocal key,baseline
            r['stage']=label
            v=invoke('read99r4.js')
            need(v.get('state')=='READ','IDENTITY_OR_READ')
            ident=parse(v['key'])
            need(isinstance(ident,list) and len(ident)==3 and all(ident) and ident[1]==UID and
                 (key is None or key==v['key']),'COPY_IDENTITY')
            key=v['key']
            need('drcError' not in v,'DRC_CALL')
            r[label]=result(v['drc'])
            r[label]['fills']=coverage(v.get('copperAfter'))
            need(coverage(v.get('copper'))==r[label]['fills'],'COPPER_CHANGED_DURING_DRC')
            for sk,dk in [('before','source'),('after','sourceAfter')]:
                raw=v[sk]
                act=fields(raw)
                need(act==ref or (act==profile and all(x[3:]==[20.4,33.8] for x in raw['vias'])),'LIVE_DIFF')
                _,state=source_state(v[dk],ref,act,raw)
                need(state[0]=='BOUND','SOURCE_ID')
                snapshot=(act,snapshot_key(raw,v[dk],state[0]))
                if baseline is None:
                    baseline=snapshot
                    r['precision']=source_precision(src,raw,v[dk])
                    need(r['precision']['classification']!='UNEXPLAINED','SOURCE_DIFF')
                    r['strict']='MATCH' if (act==ref and r['precision']['classification']=='EXACT'
                        and snapshot[1][0]==snapshot[1][2]) else 'DIFF'
                need(snapshot==baseline,'FIELD_DRIFT')
            r[label]['stable']=True
            return r[label]

        prior=check('before')
        if prior['verdict']=='PASS' and prior['fills'] and all(prior['fills'].values()):
            r.update(status='ALREADY_CLEAN',stage='DONE')
            return r
        need(prior['verdict']!='CONFLICT','DRC_CONFLICT')
        r.update(stage='REBUILD',repour='ATTEMPTED')
        op=invoke('repour99.js')
        state=op.get('state')
        r['repour']=state if state in ('RETURNED','UNCERTAIN','UNSUPPORTED','WRONG_POURS',
            'FOCUS_CHANGED','WRONG_DOCUMENT','FOCUS_CHANGED_AFTER','PRECHECK_ERROR') else 'UNCONFIRMED'
        need(state=='RETURNED','REBUILD_UNCONFIRMED')
        count=op.get('count')
        need(count is None or type(count) is int and count>=0,'REBUILD_SHAPE')
        r['returnedGroups']=count
        after=check('after')
        confirm=check('confirm')
        r['stage']='DONE'
        need(after['verdict']==confirm['verdict']=='PASS','POST_DRC_NOT_CLEAN')
        need(after['fills'] and all(after['fills'].values()) and after['fills']==confirm['fills'],'FILLS_UNCONFIRMED')
        r['status']='REPOUR_DRC_RECOVERED' if prior['verdict']=='FAIL' else 'REPOUR_DRC_CLEAN'
    except Stop as e:
        r['reason']=str(e)
    except Exception as e:
        r['reason']=type(e).__name__
    return r
