"""One native copper rebuild on the disposable CP99_R4_BUS6 copy only."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'brain'))


def check():
    required={'brain/'+x for x in ['read_copy.py','r4.py','read99r4.js','repour99.js','precision99.py','bus6r2.py','bus6r2.js','via99.py','native99.js','native99.py','folder99.py','folder98.py','desktop98.py']}
    required.update(['refs99/CP98_BUS6.epro2','refs99/CP99_R4_BUS6.epro2'])
    for line in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines():
        sha, name = line.split('  ',1)
        if name in required:
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha:
                raise ValueError('HASH')
            required.remove(name)
    if required:
        raise ValueError('FILES')


def running():
    powershell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    p=subprocess.run([str(powershell),'-NoProfile','-NonInteractive','-Command',
                      '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); '
                      'Get-Process -Name lceda-pro -ErrorAction SilentlyContinue | '
                      'Select-Object -ExpandProperty Path -Unique'],capture_output=True,timeout=12)
    paths=set(p.stdout.decode('utf-8-sig').strip().splitlines())
    if p.returncode or len(paths)!=1:
        return None
    exe=Path(paths.pop())
    if exe.is_absolute() and exe.is_file() and exe.name.lower()=='lceda-pro.exe' and ROOT not in exe.resolve().parents:
        return exe
    return None


def save(report):
    now=datetime.datetime.now(datetime.timezone.utc)
    name=now.strftime('Return_S99_R41_BUS6_%Y%m%d_%H%M%S_%f.zip')
    raw=(json.dumps(dict(report,utc=now.isoformat()),indent=2,sort_keys=True)+'\n').encode()
    digest=hashlib.sha256(raw).hexdigest()+'  report.json\n'
    with zipfile.ZipFile(ROOT/name,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.json',raw)
        z.writestr('SHA256SUMS.txt',digest)
    with zipfile.ZipFile(ROOT/name) as z:
        if z.testzip() or z.read('report.json')!=raw:
            raise OSError('ZIP')
    return name


def main(args):
    check()
    from r4 import run
    if args==['--verify']:
        print('KIT_MATCH')
        return 0
    if args:
        return 2
    print('仅对 CP99_R4_BUS6 测试副本重铺。请保持该 PCB 标签激活，不切换、不编辑。')
    exe=running()
    if exe:
        result=run(exe)
    else:
        result=dict(version='S9.9-R4.1',status='BLOCKED',reason='NO_UNIQUE_RUNNING_EDITOR',
                    live='NOT_RUN',folder='NOT_RUN',nativeDRC='NOT_RUN',release=False)
    print(result['status'],result.get('reason',''),'release=false')
    tips={'ORIGINAL_ACTIVE':'当前是原板 CP98_BUS6。请打开 CP99_R4_BUS6 副本的二维 PCB。',
          'WRONG_PROJECT':'当前工程不匹配，请打开 CP99_R4_BUS6 副本。',
          'NO_PROJECT':'尚未打开测试副本。',
          'PCB_TAB_REQUIRED':'请切换到 CP99_R4_BUS6 的二维 PCB 标签。',
          'MULTIPLE_COPY_WINDOWS':'有多个同名副本窗口，未选择任何一个。',
          'NO_COPY_WINDOW':'未识别副本窗口，请核对工程名和当前 PCB 标签。',
          'COPY_UUID_MISMATCH':'PCB 身份与测试副本不同，未执行重铺。请保留回传。',
          'NO_VISIBLE_EDITOR':'未找到可见的嘉立创编辑窗口。'}
    if result.get('reason') in tips:
        print(tips[result['reason']])
    print('重铺',result.get('repour'),'严格比对',result.get('strict'))
    for k in ['before','after','confirm']:
        if k in result:
            print(k,result[k])
    print('只需回传',save(result))
    return 0 if result['status'] in ('REPOUR_DRC_RECOVERED','REPOUR_DRC_CLEAN','ALREADY_CLEAN') else 2


if __name__=='__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print('KIT_OR_OUTPUT_ERROR 请完整解压到可写目录，确保 Python 可用。')
        sys.exit(2)
