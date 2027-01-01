"""Assemble one private Muse return. Explicit filenames only. No uploads."""
from pathlib import Path
import hashlib,io,json,sys,zipfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import batch_review,native_receipt as nr,check_sourcing
def readfile(p,cap):
    nr.need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=cap,'文件异常 '+p.name)
    return p.read_bytes()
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
        status='REPORTED_ONLY' if info.get('softwarePass') is True and set(z.namelist())==allowed else 'INCOMPLETE'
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
        src=folder/board
        missing=[n+'.png' for n in nr.SLOTS if not (src/(n+'.png')).is_file()]
        if missing:
            result['native'][board]=dict(status='INCOMPLETE',missing=missing)
            continue
        nr.need(not src.is_symlink() and src.resolve().parent==folder.resolve(),'工程目录异常')
        try:
            meta,pics=nr.register(board,src)
            fingerprints={nr.png(p) for p in pics.values()}
            nr.need(not seen.intersection(fingerprints),'两个工程重复使用同一张截图')
            seen.update(fingerprints)
        except (ValueError,OSError,KeyError) as e:
            result['native'][board]=dict(status='BLOCKED',reason=str(e)[:160])
            continue
        for n,photo in pics.items():files[board+'/'+n+'.png']=photo
        result['native'][board]=dict(status='PENDING_HUMAN',project=meta['project'],panels=meta['panels'])
    result['files']={k:nr.sha(v) for k,v in files.items()}
    files['receipt.json']=json.dumps(result,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for k,v in files.items():z.writestr(k,v)
    with zipfile.ZipFile(target) as z:nr.need(z.testzip() is None,'回传 CRC 异常')
    print(target,target.stat().st_size,nr.sha(target.read_bytes()))
    print({k:v['status'] for k,v in result['native'].items()},'release=false')
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('muse_collect.py CHECK_FOLDER NEW_ZIP')
    check_sourcing.verify()
    collect(Path(sys.argv[1]),Path(sys.argv[2]))
