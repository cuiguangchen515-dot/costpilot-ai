"""Offline joint review. Evidence and real customers never get automatic sign-off."""
from pathlib import Path
import sys,json,tempfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import procurement,review_flow,sensor_check
import custom_board as cb,delivery as de
from intake_files import need
from providers import strict

MIXED='e19b720db6f3c4a89428ee448619b114f17b629d87fc497788d3128462ff20de'
SHOTS=['first.png','closed.png','reopened.png','second.png','nets.png','erc.png']
def read(folder,name,limit=1000000):
    path=folder/name
    need(not folder.is_symlink() and not path.is_symlink() and path.resolve().parent==folder.resolve()
         and path.is_file() and 0<path.stat().st_size<=limit,name+' 缺失、为空或路径异常')
    return path.read_bytes()

def board(home):
    folder=home/'Mixed'
    spec=strict(read(folder,'input.json').decode('utf-8-sig'))
    need(cb.digest(spec)==MIXED,'工程输入不是本次混合板')
    b=strict(read(folder,'board.json').decode('utf8'))
    need(b['filename']=='CP_GEN_'+MIXED[:12].upper()+'.epro2' and b['digest']==MIXED,'混合板身份错误')
    native=read(folder,b['filename'])
    need(de.sha(native)==b['sha256']=='fab59dd4247dfc023c9d24be00c30da0d39db6b758e7b52f5b84b4a51cff0c2d','输入工程摘要变化')
    return spec,b,native

def shape(home):
    spec,b,native=board(home)
    result=cb.run(dict(action='build',spec=spec))
    now=result['board']
    keys=('parts','pads','tracks','vias','nets','unconnected','width','height','digest')
    need(all(de.pack(b[k])==de.pack(now[k]) for k in keys),'复跑板图与交付版不一致')
    check=result['checks']
    sim=check['simulation']
    need(check['sensor']['protocol']=='PASS' and check['sensor']['devices'][0]['clearance']['status']=='CLEAR'
         and len(sim['values'])==34 and not sim['failed'] and sim['referencePass'] and sim['status']=='PARTIAL'
         and not sim['electricalPass'] and not now['unconnected'],'混合板仿真或避让异常')
    return dict(status='PARTIAL',layout='MATCH',referenceMeasurements=34,
                sensor=check['sensor'],vias=len(b['vias']),routing=check['routing'],
                siliconVerified=False,release=False)

def native(home,out):
    spec,b,source=board(home)
    folder=home/'Native'
    names=['record.json',*SHOTS,'after.epro2','after.enet']
    missing=[n for n in names if not (folder/n).is_file()]
    if missing:return dict(status='MISSING',missing=missing)
    form=de.evidence_form(dict(digest=MIXED))
    form.update(project=Path(b['filename']).stem,sourceSHA256=b['sha256'],importWarnings=None)
    # A single large or incomplete evidence set must never silently disappear.
    files={};left=20000000
    for n in names:
        files[n]=read(folder,n,min(left,8000000 if n.endswith('.png') else 1500000))
        left-=len(files[n])
    metadata=de.validate_evidence({k:files[k] for k in ['record.json',*SHOTS]},form)
    r=metadata['record']
    need(r['sourceSHA256']==b['sha256'] and type(r['importWarnings'])==int and r['importWarnings']==0,
         '工程版本不符或有导入警告')
    need(r['firstChecks']==r['secondChecks'] and r['firstChecks']>=126,
         '本次复测两轮应使用同一完整检查范围，版本差异须人工确认')
    parts=cb.parse(spec)[1]
    match=de.verify_native(files['after.epro2'],files['after.enet'],source,parts,b)
    need(match['status']=='MATCH','网表或工程回读异常')
    data=de.zip_files(files)
    (out/'NativeReview.zip').write_bytes(data)
    return dict(status='PENDING_HUMAN',archiveSHA256=de.sha(data),fileChecks=metadata,native=match,
                note='仅校验文件、登记录入和导出回读。截图画面、时间顺序与铜皮仍须人工核实。')

def key(spec):
    parts=cb.parse(spec)[1]
    return sorted((p['ref'],p['value'],p['package'],tuple(a['net'] for a in p['pins'])) for p in parts)

def customer(home,out=None):
    folder=home/'Customer'
    available=[n for n in ('project.csv','project.enet') if (folder/n).exists()]
    if not available:return dict(status='MISSING',run='NOT_STARTED')
    need(len(available)==1,'请只提供一个项目输入，CSV 或 .enet')
    plan=strict(read(folder,'request.json',20000).decode('utf-8-sig'))
    need(set(plan)=={'width','height','qty','change'},'客户资料字段不全')
    change=plan.pop('change')
    need(isinstance(change,str) and 1<=len(change)<=150,'请提供一条改动要求')
    content=read(folder,available[0])
    text=content.decode('utf-8-sig')
    if available[0].endswith('.enet'):
        parsed=cb.enet(text)
        need(not parsed['warnings'],'请核准外部封装和空脚后改用接线表，不按脚数猜测')
        text=parsed['csv']
    spec=dict(plan,csv=text)
    revised=review_flow.change(spec,change)
    examples=[{k:v for k,v in row.items() if k!='title'} for row in cb.EXAMPLES]
    for n in ['switch.json','closeout/divider.json','Mixed/input.json','RFQ_RC/input.json','RFQ/input.json']:
        examples.append(strict((home/n).read_text('utf-8-sig')))
    # Include all module combinations from the 24 historical layout inputs.
    # Width, quantity, locks, and row order do not create an independent board.
    from itertools import combinations
    old=['rc','sensor','led','uart']
    eight=old+['supply','thermistor','sink','rx5']
    cases=[list(c) for count in range(1,5) for c in combinations(old,count)]
    cases+=[['invert'],['invert','sink'],['supply','rx5','invert'],old[1:]+['invert'],eight,eight+['invert']]
    examples.extend(cb.modules(c) for c in cases)
    signature=key(spec)
    need(all(signature!=key(row) for row in examples),'与已知样例重复，不能当成独立客户作品')
    if out is not None:
        summary,files=review_flow.replay(spec,change)
        need(summary['staleQuoteRejected'] and not summary['release'] and
             [s['digest'] for s in summary['states']]==[cb.digest(spec),cb.digest(revised)],'工程修订回读不一致')
        files['report.json']=de.pack(summary)
        local=out/'CustomerRehearsal.zip'
        with local.open('xb') as fp:fp.write(de.zip_files(files))
        return dict(status='REHEARSAL_ONLY',run='NOT_STARTED',sourceSHA256=de.sha(content),
            before=cb.digest(spec),after=cb.digest(revised),independence='UNVERIFIED',
            simulation=[s['simulation']['status'] for s in summary['states']],
            staleQuoteRejected=True,release=False,verifiedSavings=None,native='NOT_RUN')
    return dict(status='PREFLIGHT_ONLY',run='NOT_STARTED',sourceSHA256=de.sha(content),
                before=cb.digest(spec),after=cb.digest(revised),independence='UNVERIFIED')

def procurement_status(home):
    path,status=procurement.run(home)
    r=json.loads((path/'review.json').read_bytes())
    return dict(status=status,open=len(r['quote']['missing']),verifiedSavings=r['verifiedSavings'],
        receiptSHA256=r.get('receiptSHA256'),supplierAuthenticated=False,
        folder=path.name,partRegister=r['greenhouse']['counts'],
        registered=len(r['greenhouse']['register']['registered']),approvedForPurchase=False)

def main():
    need(sys.argv[1:] in ([],['--native']),'参数错误')
    out=Path(tempfile.mkdtemp(prefix='Joint-',dir=HERE))
    result=dict(release=False,merge=False,customerE2E='NOT_STARTED',verifiedSavings=None,
                project=MIXED,checks={})
    jobs={'native':lambda:native(HERE,out)}
    if not sys.argv[1:]:
        jobs.update(procurement=lambda:procurement_status(HERE),customer=lambda:customer(HERE,out),
                    transient=sensor_check.check,mixed=lambda:shape(HERE))
    errors=[]
    for name,fn in jobs.items():
        try:record=fn()
        except Exception as e:
            errors.append(name)
            record=dict(status='BLOCKED',reason=str(e)[:500])
        if name=='procurement' and record.get('status')=='REVIEWED':
            result['verifiedSavings']=record['verifiedSavings']
            result['savingsScope']='RC_ONLY_CNY_FEN_BATCH_BALANCED_MINUS_LOW'
        result['checks'][name]=record
        print(name,record.get('status','REFERENCE_ONLY'),record.get('reason',''),flush=True)
        (out/'summary.json').write_bytes(de.pack(result))
    print(out/'summary.json','| release=false')
    if errors:return 1
    return 0 if sys.argv[1:] and result['checks']['native']['status']=='PENDING_HUMAN' else 2

if __name__=='__main__':sys.exit(main())
