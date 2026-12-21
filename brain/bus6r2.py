"""S9.9-R2. Read-only CP98_BUS6 source cross-check and independent rule check."""
import hashlib
import json
from pathlib import Path
from native99 import REFS, cli, discover, session, reference, project, fields, delta, read, need, Stop
from via99 import via_report, sizes

SCRIPT_SHA='5c22fe0a7d4d7d42c39d718b1c937a7b4bdc40775ae0546cbaa0c088196983cd'


def source_state(src, ref, live, sample):
    status=src.get('state') if isinstance(src,dict) else None
    if status not in ('BOUND','UNBOUND'):
        allowed=('UNAVAILABLE','SIZE','FORMAT','HISTORY','DELETED','PCB_COUNT','SOURCE_ERROR')
        state=status if status in allowed else 'INVALID'
        return dict(state=state), (state,None)
    try:
        via=fields(dict(sample,vias=src['vias']))['vias']
        observed=sizes(src['vias'])
    except (ValueError,KeyError,TypeError,OverflowError):
        return dict(state='INVALID_FIELDS'),('INVALID_FIELDS',None)
    ref_count=sum((via & ref['vias']).values())
    live_count=sum((via & live['vias']).values())
    details=dict(state=status,count=sum(via.values()),sizes=observed,
                 referenceOverlap=ref_count,apiOverlap=live_count,
                 matchesReference=via==ref['vias'],matchesAPI=via==live['vias'])
    return details,(status,via)


def diagnose(exe,request=cli,*,independent=False):
    r=dict(version='S9.9-R2',case='BUS6',release=False,folder='NOT_RUN',
           referenceSha256=REFS['BUS6'],status='BLOCKED',nativeDRC='NOT_RUN',
           stage='PREPARE',strict='NOT_RUN',source='NOT_RUN')
    try:
        if independent:
            from precision99 import source_precision, snapshot_key, folder_audit
            r.update(version='S9.9-R3',precision=None)
        design=reference('BUS6')
        page=project(design)
        ref=fields(page)
        # Only the single measured R1 profile is eligible for a separate DRC.
        # It never replaces the original dimensions in the strict result.
        r1=fields(dict(page,vias=[[*row[:3],20.4,33.8] for row in page['vias']]))
        script=Path(__file__).with_suffix('.js')
        need(hashlib.sha256(read(script).replace(b'\r\n',b'\n')).hexdigest()==SCRIPT_SHA,'SCRIPT')
        r['stage']='DOCTOR'
        binary=discover(exe)
        doctor=request(binary,['doctor'])
        need(doctor.get('connected') is True and doctor.get('versionMatch') is True,'CONNECTION_OR_VERSION')
        r['stage']='SESSION'
        sessions=request(binary,['session','list'])
        sid=session(sessions,'CP98_BUS6',None)

        def invoke(key=None):
            args={'name':'CP98_BUS6','key':key,'drc':key is not None}
            out=request(binary,['invoke','--session',sid,'--code-file',str(script),'--args',
                                json.dumps(args,separators=(',',':')),'--timeout','90000'])
            state=out.get('state')
            need(state=='READ',state if state in ('FOCUS_CHANGED','PAD_OWNER','WRONG_DOCUMENT','API_ERROR') else 'REPLY')
            need(type(out['key']) is str and 0<len(out['key'])<1024 and
                 (key is None or key==out['key']),'IDENTITY')
            return out

        r['stage']='LIVE'
        v=invoke()
        before=fields(v['before'])
        r['liveDiff']=delta(ref,before)
        r['strict']='MATCH' if ref==before else 'DIFF'
        r['viaAudit']=via_report(ref['vias'],before['vias'],v['before']['vias'])
        r['source'],src=source_state(v.get('source'),ref,before,v['before'])
        r['profile']='EXACT' if before==ref else 'R1_OBSERVED' if before==r1 and all(
            row[3:]==[20.4,33.8] for row in v['before']['vias']) else 'OTHER'
        need(r['profile']!='OTHER','NEW_LIVE_DIFF')
        if independent:
            # A design rule check describes the active document. Source equality is
            # evaluated separately and never inferred from the DRC response.
            initial=snapshot_key(v['before'],v.get('source'),src[0])
            if src[0]=='BOUND':
                r['precision']=source_precision(page,v['before'],v['source'])
        elif src[0]=='BOUND':
            need(src[1] in (ref['vias'],before['vias']),'NEW_SOURCE_DIFF')
        r.update(stage='DRC',nativeDRC='UNCONFIRMED')
        again=invoke(v['key'])
        if 'drcError' in again:
            need(False,again['drcError'] if again['drcError'] in ('DRC','DETAILS','DRC_SHAPE') else 'DRC_ERROR')
        for which,source in [('before','source'),('after','sourceAfter')]:
            fresh=fields(again[which])
            need(fresh==before,'LIVE_CHANGED')
            _,check=source_state(again.get(source),ref,fresh,again[which])
            need(check==src,'SOURCE_CHANGED')
            if independent:
                need(initial==snapshot_key(again[which],again.get(source),check[0]),'RAW_VIA_CHANGED')
        passed,groups=again['drc']['passed'],again['drc']['groups']
        need(type(passed) is bool and type(groups) is int and groups>=0,'DRC_SHAPE')
        r.update(drcBoolean=passed,drcGroups=groups,stable=True,
                 nativeDRC='PASS' if passed and groups==0 else 'FAIL' if not passed else 'CONFLICT')
        if independent:
            r.update(folder_audit(sessions,sid,v['key'],design))
            r['sourceExact']=bool(r['precision'] and r['precision']['classification']=='EXACT')
            r['apiViaExact']=initial[0]==snapshot_key(page,None,None)[0]
        r['stage']='DONE'
        need(r['nativeDRC']=='PASS','DRC_NOT_CLEAN')
        if independent:
            need(src[0]=='BOUND','SOURCE_UNCONFIRMED')
            need(r['precision']['classification']!='UNEXPLAINED','NEW_SOURCE_DIFF')
            need(r['sourceExact'] and r['apiViaExact'],'STRICT_VIA_DIFF')
            need(r['folder'] in ('NOT_RUN','FOLDER_FIELDS_MATCH'),'FOLDER_UNCONFIRMED')
        need(r['strict']=='MATCH','STRICT_VIA_DIFF')
        need(src[0]=='BOUND' and src[1]==ref['vias'],'SOURCE_UNCONFIRMED')
        r['status']='BUS6_FIELDS_AND_DRC_MATCH'
    except Stop as e:
        r['reason']=str(e)
    except Exception as e:
        r['reason']=type(e).__name__
    return r
