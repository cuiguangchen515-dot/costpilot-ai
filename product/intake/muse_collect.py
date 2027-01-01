"""Assemble one private Muse return. Explicit filenames only. No uploads."""
from pathlib import Path
import hashlib,io,json,sys,zipfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import batch_review,native_receipt as nr,check_sourcing
def readfile(p,cap):
    nr.need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=cap,'文件异常 '+p.name)
    return p.read_bytes()
import field_session as fs

def counts(data,project):
    import datetime,re
    nr.need(set(data)=={'project','editor','observedAt','erc','first','second','airwires','saved','bothTabsClosed','reopenedSame'}
        and data['project']==project,'项目或记录字段不符')
    for key,limit in (('erc',4),('first',2),('second',2)):
        nr.need(type(data[key])==list and len(data[key])==limit,'检查计数列数错误')
    values=data['erc']+data['first']+data['second']+[data['airwires']]
    flags=[data[k] for k in ('saved','bothTabsClosed','reopenedSame')]
    nr.need(all(v is None or type(v)==int and 0<=v<100000 for v in values)
            and all(v is None or type(v)==bool for v in flags),'计数必须为非负整数，状态须为布尔值')
    if data['editor'] is not None:
        nr.need(re.fullmatch(r'V?\d{1,3}\.\d{1,3}\.\d{1,6}',data['editor']),'编辑器版本格式错误')
    if data['observedAt'] is not None:
        dt=datetime.datetime.fromisoformat(data['observedAt'])
        nr.need(dt.tzinfo is not None and len(data['observedAt'])<=32,'现场时间须有时区')
    if any(v is not None and v!=expected for v,expected in zip(values,[0,0,0,0,126,0,126,0,0])) or False in flags:
        return 'BLOCKED'
    if None in values+flags+[data['editor'],data['observedAt']]:return 'INCOMPLETE'
    return 'DECLARED_ONLY'

def check_pair(board,original,raw,enet):
    sys.path.insert(0,str(HERE/'CostPilot/brain'))
    import custom_board as cb
    spec=nr.load('Cases/'+board+'.json')
    base=nr.load('Cases/'+board+'.result.json')['board']
    nr.need(nr.sha(original)==base['sha256'] and cb.digest(spec)==base['digest'],'基线不符')
    size,parts,nets=cb.parse(spec)
    places,_=cb.place(parts,size)
    compare=dict(parts=places,nets=nets,width=size[0],height=size[1],antenna=[])
    return cb.de.verify_native(raw,enet,original,parts,compare)

def evidence(folder,board,seen,files):
    src=folder/board
    nr.need(not src.is_symlink() and src.resolve().parent==folder.resolve(),'工程目录异常')
    project=nr.load('Cases/'+board+'.result.json')['board']['filename'][:-6]
    missing=[n+'.png' for n in nr.SLOTS if not (src/(n+'.png')).is_file()]
    result=dict(project=project,status='INCOMPLETE',missingPanels=missing,counts='MISSING',readback='MISSING')
    prefix=board+'/'
    if (src/'counts.json').exists():
        data=json.loads(readfile(src/'counts.json',4000).decode('utf-8-sig'))
        result['counts']=counts(data,project)
        files[prefix+'counts.json']=fs.jsonbytes(data)
    fn=['reopened.epro2','reopened.enet']
    result['missingExports']=[f for f in fn if not (src/f).is_file()]
    if not result['missingExports']:
        raw=readfile(src/fn[0],1500000)
        enet=readfile(src/fn[1],1000000)
        original=(HERE/'Cases'/(project+'.epro2')).read_bytes()
        reply=check_pair(board,original,raw,enet)
        nr.need(reply['status']=='MATCH','原生文件不符')
        result.update(readback='MATCH',identicalToInput=raw==original)
        files[prefix+fn[0]]=raw
        files[prefix+fn[1]]=enet
    if not missing:
        meta,pics=nr.register(board,src)
        fingerprints={nr.png(p) for p in pics.values()}
        nr.need(not seen.intersection(fingerprints),'跨工程重复截图')
        seen.update(fingerprints)
        for n,photo in pics.items():files[prefix+n+'.png']=photo
        result['panels']=meta['panels']
    if result['counts']=='BLOCKED':
        result['status']='BLOCKED'
    elif not missing or result['readback']=='MATCH' and result['counts']=='DECLARED_ONLY':
        result.update(status='PENDING_HUMAN',basis='SIX_PNG' if not missing else 'EXPORTS_AND_DECLARATION')
    return result

def collect(folder,target):
    nr.need(not folder.is_symlink() and not folder.resolve().is_relative_to(HERE),'现场资料放在补验包之外')
    nr.need(not target.resolve().is_relative_to(HERE),'请在包外保存回传')
    manifest=nr.sha((HERE/'SHA256SUMS.txt').read_bytes())
    raw=readfile(folder/'Muse_return_Offline.zip',12000000)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=[Path(job[0]).name+'.log' for job in batch_review.plan_jobs(folder,folder)]
        allowed=set(names+['summary.json','joint.json','supply.json'])
        nr.need(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())<=allowed
                and 'summary.json' in z.namelist() and sum(i.file_size for i in z.infolist())<=25000000
                and not z.testzip(),'离线回传成员异常，请检查是否混入私件')
        info=json.loads(z.read('summary.json'))
        nr.need(info['manifestSHA256']==manifest and info['release'] is False
                and info['verifiedSavings'] is None,'离线回传与本包不符')
        expected={job[0]:2 if job[0]=='finish_review.py' else 0 for job in batch_review.plan_jobs(folder,folder)}
        status='REPORTED_ONLY' if (info.get('softwarePass') is True and set(z.namelist())==allowed and
            info.get('failedTasks')==[] and info.get('tests')==expected and
            all(type(rc)==int for rc in info['tests'].values())) else 'INCOMPLETE'
    files={'Muse_return_Offline.zip':raw}
    result=dict(offline=status,manifestSHA256=manifest,native={},release=False,merge=False,
                verifiedSavings=None,realCustomer='NOT_STARTED',operator='MISSING')
    fields=folder/'field.json'
    if fields.exists():
        data=json.loads(readfile(fields,5000).decode('utf-8-sig'))
        expected=json.loads((HERE/'field.template.json').read_bytes())
        nr.need(data.keys()==expected.keys() and all(s in ('UNKNOWN','OBSERVED','BLOCKED','NOT_RUN','INCOMPLETE') for s in data.values()),
                '现场表格仅填写模板规定的枚举')
        result['operator']=data
    seen=set()
    for board in ('V33','Nine'):
        try:
            result['native'][board]=evidence(folder,board,seen,files)
        except Exception as e:
            result['native'][board]=dict(status='BLOCKED',reason=type(e).__name__)
            print(board,'证据有误，请先核对文件与工程配对',str(e)[:130])
    result['interaction']=dict(status='NOT_RUN')
    log=folder/'events.jsonl'
    if log.exists():
        seed=fs.seedof(folder)
        entries=[json.loads(line) for line in readfile(log,150000).decode('utf8').splitlines()]
        result['interaction']=fs.evaluate(entries)
        files['events.json']=fs.jsonbytes(dict(synthetic=True,seed=seed,events=entries))
    observed=result['operator'] if isinstance(result['operator'],dict) else {}
    required=['independent_project','synthetic_trial','schematic_pcb_cross_probe','workbench_request_response',
              'invalid_input_no_export','edited_project_old_archive_invalid',
              'source_clean_clone','ci_windows','ci_ubuntu','native_v33','native_nine']
    result['pending']=[k for k in required if observed.get(k)!='OBSERVED']
    result['ci']='CHECK_GITHUB_SEPARATELY'
    result['quoteStatus']='INCOMPLETE'
    result['evidenceScope']='OPERATOR_RECORDS_ONLY'
    result['review']='PENDING_HUMAN'
    if result['pending'] or result['offline']!='REPORTED_ONLY' or result['interaction']['status']!='PENDING_HUMAN' or any(
          b['status']!='PENDING_HUMAN' for b in result['native'].values()):
        result['review']='INCOMPLETE'
    if 'BLOCKED' in observed.values() or result['interaction']['status']=='BLOCKED' or any(b['status']=='BLOCKED' for b in result['native'].values()):
        result['review']='BLOCKED'
    result['files']={k:nr.sha(v) for k,v in files.items()}
    files['receipt.json']=json.dumps(result,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for k,v in files.items():z.writestr(k,v)
    with zipfile.ZipFile(target) as z:
        nr.need(z.testzip() is None and set(z.namelist())==set(files) and
                all(z.read(k)==v for k,v in files.items()),'回传重读异常')
        print('实际入包文件',z.namelist())
    print('review=',result['review'],'interaction=',result['interaction'],'pending=',result['pending'])
    print(target,target.stat().st_size,nr.sha(target.read_bytes()))
    print({k:v['status'] for k,v in result['native'].items()},'release=false')
    return result
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('muse_collect.py CHECK_FOLDER NEW_ZIP')
    check_sourcing.verify()
    result=collect(Path(sys.argv[1]),Path(sys.argv[2]))
    sys.exit(0 if result['review']=='PENDING_HUMAN' else 2)
