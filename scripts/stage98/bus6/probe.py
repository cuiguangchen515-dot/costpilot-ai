"""Single-use read-only diagnostic for a pre-existing CostPilot CP98_BUS6 window."""
import datetime, hashlib, json, os, re, subprocess, sys, zipfile
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent
EXPECTED = dict(refs=sorted("J1 J2 U2 U3 U4 R1 R2 R3 C1 C2 C3 C4".split()),
                nets=sorted("ALERT GND IO0 IO1 IO2 IO3 SCL SDA VCC".split()),
                tracks=107, vias=38)
REFERENCE = "4710844a9d6122f686cc7162ffbe7563c3a3b4d1ec119ca2a69abbc29082d601"
class Stop(Exception):
    pass

def need(test, reason):
    if not test:
        raise Stop(reason)

def verify():
    expected = {'probe.py','read.js','Start.cmd','README.md','REVIEW.md','COMMIT.txt','LICENSE','test_probe.py'}
    for line in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines():
        digest, name = line.split('  ',1)
        need(name in expected and hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,'KIT_CHANGED')
        expected.remove(name)
    need(not expected,'KIT_MISSING')

def discover():
    need(sys.platform=='win32','WINDOWS_REQUIRED')
    # Use the running editor binary, never search the current working directory.
    system = Path(os.environ['SystemRoot'])/'System32'
    cmd = system/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    paths = set()
    try:
        x = subprocess.run([str(cmd),'-NoProfile','-NonInteractive','-Command',
             '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); '
             'Get-Process -Name lceda-pro -ErrorAction SilentlyContinue | '
             'Select-Object -ExpandProperty Path -Unique'],timeout=10,capture_output=True)
        if x.returncode==0:
            paths={Path(p.strip()) for p in x.stdout.decode('utf-8-sig').splitlines() if p.strip()}
    except (OSError,UnicodeError,subprocess.SubprocessError):
        pass
    need(len(paths)<=1,'MULTIPLE_INSTALLS')
    if paths:
        exe=paths.pop()
    else:
        exe=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'lceda-pro/lceda-pro.exe'
        if not exe.is_file():
            exe=Path(input('未找到安装位置。可输入官方 lceda-pro.exe 完整路径，直接回车则停止。\n').strip().strip('"'))
    need(exe.is_absolute() and exe.is_file() and exe.resolve().name.lower()=='lceda-pro.exe'
         and not exe.resolve().is_relative_to(ROOT),'CLI_NOT_FOUND')
    return str(exe)

def call(exe, args):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('OPENAI_','DEEPSEEK_','COSTPILOT_'))}
    x=subprocess.run([exe,*args],shell=False,capture_output=True,timeout=35,env=env,stdin=subprocess.DEVNULL)
    need(x.stdout,'CLI_EXIT' if x.returncode else 'EMPTY_STDOUT')
    need(len(x.stdout)<=2_000_000,'OVERSIZE')
    try:
        data=json.loads(x.stdout.decode('utf-8-sig'))
    except ValueError:
        raise Stop('INVALID_JSON')
    need(isinstance(data,dict),'REPLY')
    if data.get('ok') is not True:
        err=data.get('error')
        code=err.get('code') if isinstance(err,dict) else None
        raise Stop(code if code in ('REQUEST_TIMEOUT','SESSION_NOT_FOUND','EDITOR_NOT_RUNNING',
                   'INVALID_ARGUMENT','UNKNOWN_COMMAND','SESSION_CLOSED','VERSION_MISMATCH') else 'CLI_ERROR')
    need(x.returncode==0,'CLI_EXIT')
    value=data.get('value')
    need(type(value)==(list if args[0]=='session' else dict),'REPLY')
    return value

def select(rows,r):
    visible=[s for s in rows if isinstance(s,dict) and s.get('status')=='alive' and s.get('headless') is False]
    r['visible']=len(visible)
    matches=[]
    for s in visible:
        p=s.get('path')
        if p:
            if type(p)==str and PureWindowsPath(p).name=='CP98_BUS6.eprj3':
                matches.append(s)
        elif re.search(r'(?<![\w.-])CP98_BUS6(?![\w.-])',str(s.get('title',''))):
            matches.append(s)
    r['named']=len(matches)
    need(visible,'NO_VISIBLE_SESSION')
    need(len(matches)<=1,'AMBIGUOUS_SESSION')
    if matches:
        r['selection']='NAMED'
        target=matches[0]
    else:
        # Single pathless window may have only a generic title. JS checks project identity first.
        need(len(visible)==1 and not visible[0].get('path'),'TARGET_UNCONFIRMED')
        r['selection']='SINGLE_PATHLESS'
        target=visible[0]
    key=target.get('sessionId')
    need(isinstance(key,str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,159}',key),'SESSION_ID')
    return key

def run(find=discover,request=call):
    r=dict(version='S9.8-BUS6.1',sample='CP98_BUS6',referenceSha256=REFERENCE,
           release=False,nativeDRC='NOT_RUN',folder='NOT_RUN',gateway='NOT_RUN',
           stage='discover',status='BLOCKED',connected='UNKNOWN',versionMatch='UNKNOWN',
           invoke='NOT_RUN',summary='NOT_RUN')
    try:
        exe=find()
        r['stage']='doctor'
        d=request(exe,['doctor'])
        for k in ('connected','versionMatch'):
            if type(d.get(k))==bool:
                r[k]=d[k]
        r['channelReported']=bool(d.get('resultChannel'))
        need(r['connected'] is True,'NO_CONNECTION' if r['connected'] is False else 'DOCTOR_SHAPE')
        need(r['versionMatch'] is not False,'VERSION_MISMATCH')
        r['stage']='session'
        key=select(request(exe,['session','list']),r)
        r.update(stage='invoke',invoke='ATTEMPTED')
        v=request(exe,['invoke','--session',key,'--code-file',str(ROOT/'read.js'),'--timeout','20000'])
        r.update(invoke='RETURNED',stage='document')
        state=v.get('state')
        if state=='API_ERROR' and v.get('step') in ('DOCUMENT','COMPONENTS','NETS','LINES','VIAS','RECHECK'):
            r['apiStep']=v['step']
        need(state=='READ',state if state in ('API_ERROR','NOT_PCB','WRONG_PROJECT','UNCONFIRMED_DOCUMENT',
                                              'FOCUS_CHANGED','SHAPE') else 'UNEXPECTED_REPLY')
        r.update(stage='compare',counts={},checks={})
        for k,expected in EXPECTED.items():
            val=v.get(k)
            if isinstance(expected,list):
                need(type(val)==list and all(type(x)==str for x in val),'FIELD_SHAPE')
                r['counts'][k]=len(val)
                r['checks'][k]=sorted(val)==expected
            else:
                need(type(val)==int and 0<=val<=1000000,'FIELD_SHAPE')
                r['counts'][k]=val
                r['checks'][k]=val==expected
        r['summary']='MATCH' if all(r['checks'].values()) else 'DIFF'
        need(r['summary']=='MATCH','SUMMARY_DIFF')
        need(r['versionMatch'] is True,'VERSION_UNCONFIRMED')
        r.update(status='CLI_BUS6_SUMMARY_MATCH',stage='done')
    except Stop as e:
        r['reason']=str(e)
    except subprocess.TimeoutExpired:
        r['reason']='TIMEOUT'
    except (KeyboardInterrupt,EOFError):
        r['reason']='STOPPED'
    except Exception:
        r['reason']='LOCAL_ERROR'
    return r

def pack(r,folder=ROOT):
    now=datetime.datetime.now(datetime.timezone.utc)
    p=folder/now.strftime('Return_S98_BUS6_%Y%m%d_%H%M%S_%f.zip')
    raw=(json.dumps(dict(r,utc=now.isoformat()),sort_keys=True,indent=2)+'\n').encode()
    h=hashlib.sha256(raw).hexdigest()+'  report.json\n'
    with zipfile.ZipFile(p,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.json',raw)
        z.writestr('SHA256SUMS.txt',h)
    with zipfile.ZipFile(p) as z:
        need(z.testzip() is None and z.read('report.json')==raw and z.read('SHA256SUMS.txt')==h.encode(),'ZIP')
    return p

def main():
    verify()
    if sys.argv[1:]==['--verify']:
        print('KIT_MATCH')
        return 0
    need(not sys.argv[1:],'ARGUMENTS')
    print('只读检查 CP98_BUS6。请保持 PCB 标签激活，不切换工程。')
    r=run()
    print(r['status'],r['stage'],r.get('reason',''),'release=false')
    print('只发回同目录下的',pack(r).name)
    return 0 if r['status']=='CLI_BUS6_SUMMARY_MATCH' else 2

if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception:
        print('KIT_OR_OUTPUT_ERROR 请确认完整解压到新的可写目录。')
        sys.exit(2)
