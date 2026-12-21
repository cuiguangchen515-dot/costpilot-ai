"""One guarded rebuild of the disposable BUS6 copy."""
from read_copy import NAME, UID, COPY, HASH, measure, need, cli, project, reference


def run(exe,request=cli):
    scripts=dict(HASH, **{'repour99.js':'0cee6bcc5e4702eb4b278c09923a353b7e6c53ed9a9b75aec0c1dd8bb33a83c4'})
    return measure(exe,request,'S9.9-R4.1',recover,scripts=scripts)


def recover(r,check,invoke,key,sessions,sid):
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
