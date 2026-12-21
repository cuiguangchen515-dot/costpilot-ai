"""Read-only observation of a save/close/reopen cycle on the R4 copy."""
from read_copy import cli, measure, need, NAME, reference
from precision99 import folder_audit


def run(exe, request=cli, pause=input):
    def observe(r,check,invoke,key,sessions,sid):
        def tabs(label,expected):
            r['stage']=label
            d=invoke('tabs99.js')
            need(d.get('state')!='PROJECT_CHANGED','PROJECT_CHANGED')
            need(d.get('state')=='TABS' and type(d.get('present')) is bool and
                 type(d.get('pcbs')) is int and type(d.get('total')) is int and
                 0<=d['pcbs']<=d['total'],'TAB_API_UNAVAILABLE')
            need(d['total']>0,'KEEP_SCHEMATIC_OPEN')
            need(d['present']==expected and d['pcbs']==int(expected),
                 'ONE_PCB_REQUIRED' if expected else 'PCB_STILL_OPEN')
            r[label]=True

        before=check('before')
        need(before['verdict']=='PASS','INITIAL_DRC_NOT_CLEAN')
        need(before['fills'] and all(before['fills'].values()),'INITIAL_FILL_MISSING')
        tabs('openObserved',True)
        pause('初测通过。请在 CP99_R4_BUS6 保存 PCB，等保存完成后只关闭 PCB 标签。保持原理图打开，先不要重开。回到此窗口按回车。')
        tabs('closedObserved',False)
        pause('已确认 PCB 标签关闭。请在同一窗口重开该副本的二维 PCB，加载完毕后回到此窗口按回车。不要手动重铺。')
        after=check('after',reopen=True)
        tabs('reopenedObserved',True)
        confirm=check('confirm')
        need(after['verdict']==confirm['verdict']=='PASS','REOPEN_DRC_NOT_CLEAN')
        need(after['fills']==confirm['fills']==before['fills'],'REOPEN_FILL_CHANGED')
        r['stage']='FOLDER'
        r.update(folder_audit(sessions,sid,key(),reference('BUS6'),expected=NAME))
        r.update(status='REOPEN_DRC_CLEAN',stage='DONE')

    return measure(exe,request,'S9.9-R4.2',observe)