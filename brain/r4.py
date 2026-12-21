"""Compare native DRC before and after one rebuild, only on a disposable BUS6 copy."""
import json
import re
import hashlib
from pathlib import Path, PureWindowsPath
from native99 import ROOT,cli,need,discover,reference,fields,project,read,Stop,REFS,parse
from bus6r2 import source_state
from precision99 import source_precision, snapshot_key

NAME='CP99_R4_BUS6'
UID='5f37feba27a2288f'
COPY='3ed310bbda8f70853b7741fb1d8f25496ef47be12440da57768eebeea7c4ef4f'
HASH={'read99r4.js':'e9f6ed6f231001fe7660ad73cf2c7ada1ada486734f5abe9dbf7552b570e733e',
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


def select_copy(rows,report):
    """Select only a unique named window or the sole pathless editor for identity checks."""
    need(isinstance(rows,list),'SESSION_LIST')
    visible=[s for s in rows if isinstance(s,dict) and s.get('status')=='alive' and s.get('headless') is False]
    def named(s):
        path=s.get('path')
        if path:
            return isinstance(path,str) and PureWindowsPath(path).name==NAME+'.eprj3'
        return bool(re.search(r'(?<![\w.-])'+re.escape(NAME)+r'(?![\w.-])',str(s.get('title') or '')))
    found=[s for s in visible if named(s)]
    report['windows']=dict(visible=len(visible),matched=len(found))
    need(visible,'NO_VISIBLE_EDITOR')
    need(len(found)<=1,'MULTIPLE_COPY_WINDOWS')
    if found:
        selected=found[0]
        report['selection']='NAMED_COPY'
    else:
        need(len(visible)==1 and not visible[0].get('path'),'NO_COPY_WINDOW')
        selected=visible[0]
        report['selection']='SINGLE_PATHLESS_IDENTITY_CHECK'
    sid=selected.get('sessionId')
    need(isinstance(sid,str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,159}',sid),'SESSION_ID')
    need(sum(s.get('sessionId')==sid for s in visible)==1,'DUPLICATE_SESSION_ID')
    return sid


def run(exe,request=cli):
    r=dict(version='S9.9-R4.1',case=NAME,status='BLOCKED',release=False,originalSha256=REFS['BUS6'],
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
        r['stage']='SESSION'
        sid=select_copy(request(exe,['session','list']),r)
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
            state=v.get('state')
            need(state=='READ',state if state in ('NO_PROJECT','ORIGINAL_ACTIVE','WRONG_PROJECT',
                 'PCB_TAB_REQUIRED','COPY_UUID_MISMATCH','PARENT_OR_TAB_MISMATCH','FOCUS_CHANGED',
                 'PAD_OWNER','API_ERROR') else 'IDENTITY_OR_READ')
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
