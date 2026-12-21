"""Local desktop pilot. Run this from the supplied standalone kit. No uploads."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,os,re,sys,zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT if (ROOT/'folder98.py').is_file() else ROOT.parents[1]/'brain'))
import desktop98 as driver
import folder98 as f

def digest(p):
    return hashlib.sha256(f.read(p)).hexdigest()

def verify():
    checked=set()
    for line in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines():
        h,n=line.split('  ',1)
        f.need('/' not in n and '\\' not in n and n not in checked and digest(ROOT/n)==h,'KIT_CHANGED')
        checked.add(n)
    f.need({'start.py','desktop98.py','folder98.py','CP98_RC.epro2'}<=checked,'KIT_MISSING')
    print('MATCH',len(checked),'release=false')

def archive(data):
    dest=ROOT/('Return_S98_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.zip')
    data.update(release=False,nativeDRC='NOT_RUN',utc=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    raw=(json.dumps(data,sort_keys=True,indent=2)+'\n').encode()
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.json',raw)
        z.writestr('SHA256SUMS.txt',hashlib.sha256(raw).hexdigest()+'  report.json\n')
    with zipfile.ZipFile(dest) as z:
        f.need(z.testzip() is None and z.read('report.json')==raw,'ZIP')
    print('请仅回传同目录的',dest.name)
    return dest

def pick():
    try:
        from tkinter import Tk,filedialog
        app=Tk()
        app.withdraw()
        try:
            return filedialog.askopenfilename(title='选择 CP98_RC 的本地工程索引',filetypes=[('EDA','*.eprj3')])
        finally:app.destroy()
    except Exception:
        return input('输入 CP98_RC 的 .eprj3 完整路径，回车取消：').strip().strip('"')

def test_active(exe,reference,runner=driver.subprocess.run):
    # Select only an exact file name or a matching, delimited title. Never select the first window.
    sessions=driver.call(exe,['session','list'],runner)
    matches=[]
    for s in sessions:
        if not isinstance(s,dict) or s.get('status')!='alive':continue
        path=s.get('path')
        if path:
            if type(path)==str and Path(path).name=='CP98_RC.eprj3':
                matches.append(s)
        elif re.search(r'(?<![\w.-])CP98_RC(?![\w.-])',str(s.get('title',''))):
            matches.append(s)
    f.need(len(matches)<=1,'SESSION_NOT_UNIQUE')
    if not matches:return None
    s=matches[0]
    if s.get('path'):
        return driver.report('live',Path(s['path']),reference,exe,'auto',runner)
    # A cloud-only window cannot prove a folder match. Require the original PCB UUID as well.
    with zipfile.ZipFile(reference) as z:
        data=f.docs(z.read(f.single(n for n in z.namelist() if n.endswith('.epru'))))
    uid,board=f.single((u,v) for (k,u),v in data.items() if k=='PCB')
    counts,sig,state=f.summarize([v for (k,_),v in data.items() if k=='SCH_PAGE'],board)
    driver.invoke(exe,s['sessionId'],dict(state=state,signature=sig,report=counts,uid=uid),runner)
    return dict(status='CLI_SUMMARY_ONLY',folder='NOT_RUN',live='LIVE_PCB_SUMMARY_MATCH',
                referenceCounts=counts,referenceSha256=digest(reference),nativeDRC='NOT_RUN',release=False)

def start():
    verify()
    if sys.argv[1:]==['--verify']:return 0
    exe=os.environ.get('COSTPILOT_EDA_EXE') or None
    if not exe and driver.discover() is None:
        print('未在 PATH 或默认目录找到桌面 CLI。可在本机输入官方 lceda-pro.exe 的完整路径，或直接回车记录缺项。')
        exe=input('路径：').strip().strip('"') or None
    result={'version':'S9.8','sample':'RC','status':'BLOCKED','probe':driver.report('probe',exe=exe)}
    try:
        status=result['probe']['status']
        print('连接检查',status)
        if status!='CLI_CONNECTED_ONLY':
            result['status']=status
            return 2
        print('仅在隔离工作区导入本包 CP98_RC.epro2 一次。已导入则不要重复。')
        print('保存为本地文件夹工程后激活 PCB 标签，等待保存完成。不要改线、同步变更或重铺。')
        print('继续将读取本机会话列表，仅匹配 CP98_RC，不回传路径和会话信息。')
        if input('准备好按回车继续。有冲突或警告请键入 N 停止：').strip():
            result['status']='STOPPED'
            return 2
        ref=ROOT/'CP98_RC.epro2'
        run=test_active(driver.discover(exe),ref)
        if run is None:
            print('未自动识别目标。请仅选择刚导入的 CP98_RC 本地 .eprj3 文件。没有则取消。')
            idx=pick()
            f.need(bool(idx),'NO_SELECTED_INDEX')
            run=driver.report('live',Path(idx),ref,exe,'auto')
        result.update(check=run,status=run['status'])
        return 0 if result['status']=='LIVE_PCB_SUMMARY_MATCH' else 2
    except f.Stop as exc:
        result['reason']=str(exc)
        return 2
    except (Exception,KeyboardInterrupt) as exc:
        result['reason']=type(exc).__name__
        return 2
    finally:
        print(result['status'],'release=false')
        archive(result)

if __name__=='__main__':
    try:sys.exit(start())
    except Exception as e:
        print('BLOCKED',type(e).__name__,'请确认完整解压并使用可写文件夹。')
        sys.exit(2)
