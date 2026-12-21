"""Reproduce offline checks using unzipped S7.1 and S7.2 returns, S7.2 reference and S7.3 native copies."""
from native73 import *
from web72 import compare
from unittest.mock import patch
from copy import deepcopy
import tempfile

def test(ref,old,new,native):
    for label in ['RC','RC_LOCAL']:
        src=new/label;project=src/'after.epro2';enet=src/'after.enet'
        p=preview(src/'import-changes.csv')
        rows=p['selected']
        other=[r for r in p['other'] if r[1]=='新增设计规则']
        check(len(other)==1 and other[0][-1]=='copperThickness2oz','RULE_PREVIEW')
        x=compare('RC',project,enet)
        found=delta(pcb_of(docs(project)),parts(enet))
        check(sorted(found)==sorted(r for r in rows if r[0] in ('删除属性','修改属性')) and len(found)==12,'PROPERTIES')
        nets=[['修改网络',q['pin'].replace('.',':'),q['pcb'],q['enet']] for q in x['diff']]
        check(sorted(found+nets)==sorted(rows) and len(nets)==(8 if label=='RC_LOCAL' else 0),'NETWORK_ROWS')
        print(label,'verified CSV',len(found),'attributes',len(nets),'net deltas; 1 unselected design rule')
    raw=new/'RC'
    pr=audit('RC',ref/'RC',raw/'after.epro2',raw/'after.enet')
    check(pr==json.loads((raw/'comparison.json').read_bytes()) and pr['fileCheck']=='MATCH','ORIGINAL_REPORT')
    check(check73('RC',ref/'RC',raw/'after.epro2',raw/'after.enet')['decision']=='BLOCKED','OLD_RC_FALSE_POSITIVE')
    print('S7.2 RC original MATCH reproduced; S7.3 rejects the 12 attribute differences')
    run(ref)
    for n in contract:
        base=(new if n=='RC' else old)/n
        enet=base/'after.enet'
        project=native/('CP73_'+n+'_NATIVE.epro2')
        with tempfile.TemporaryDirectory() as td:
            temp=Path(td)/project.name
            rec=build(n,ref/n,base,temp)
            check(sha(project)==sha(temp),'NOT_REPRODUCIBLE')
        before=docs(base/'after.epro2');after=docs(project)
        a=pcb_of(before);b=pcb_of(after)
        for k in ('RULE','PAD_NET','NET','POLY','POUR','RULE_SELECTOR'):
            check(items(a,k)==items(b,k),'UNEXPECTED_CHANGE '+k)
        check(not items(b,'POURED') and len(items(a,'POURED'))==2,'FILL')
        result=check73(n,ref/n,project,enet)
        check(result['decision']=='BLOCKED' and set(result['issues'])=={'GND_POURS','NO_FRESH_FILL_RECORDS'},'NO_FILLS_GATE')
        print(n,'deterministic; unchanged rules and pad nets;',rec['pins'],'pins;',len(rec['sourcePropertyDiff']),'-> 0 compared property differences; zero cached fills')
        # Model only the record shape in memory. No generated result saved as actual native evidence.
        def control(fault):
            copy=deepcopy(after);pcb=pcb_of(copy)
            for id_,p in items(pcb,'POUR'):
                pcb.append(('POURED',dump(['POURED',id_]),{'pourFill':[{'mock':True}]}))
            def attr(key):return next(q for _,q in items(pcb,'ATTR') if q['key']==key)
            c=items(pcb,'COMPONENT')[0][1]
            if fault=='name':attr('Name')['value']='wrong'
            elif fault=='channel':c['attrs']['Channel ID']='wrong'
            elif fault=='datasheet':pcb.append(('ATTR','mock',dict(key='Datasheet',value='',parentId=attr('Name')['parentId'])))
            elif fault=='label':attr('Designator')['x']+=100
            elif fault=='pose':c['x']+=3
            elif fault=='outline':items(pcb,'POLY')[0][1]['path'][0]+=10
            elif fault=='via':items(pcb,'VIA')[0][1]['holeDiameter']=11.81
            elif fault=='trace':items(pcb,'LINE')[0][1]['width']+=3
            elif fault=='pad':items(pcb,'PAD_NET')[0][1]['padNet']='WRONG'
            with patch('web73.docs',return_value=copy),patch('web72.docs',return_value=copy),patch('native.docs',return_value=copy):
                report=check73(n,ref/n,project,enet)
                check(not report['release'] and report['nativeDRC']=='UNKNOWN','NATIVE_OVERCLAIM')
                expected='BLOCKED' if fault else 'PENDING_NATIVE_DRC'
                check(report['decision']==expected,'GUARD '+n+' '+fault)
        for key in ('','name','channel','datasheet','label','pose','outline','via','trace','pad'):control(key)
    print('6 simulated positive controls pending DRC; 54/54 simulated faults blocked. No live EDA.')
if __name__=='__main__':test(*map(Path,sys.argv[1:]))
