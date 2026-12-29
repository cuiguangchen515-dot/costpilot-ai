"""Windows one-shot audit of the existing CP98_BUS6 tab. No project/clipboard writes."""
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
    required={'brain/'+x for x in ['precision99.py','bus6r2.py','bus6r2.js','via99.py','native99.js','native99.py','folder99.py','folder98.py','desktop98.py']}
    required.add('refs99/CP98_BUS6.epro2')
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
    name=now.strftime('Return_S99_R3_BUS6_%Y%m%d_%H%M%S_%f.zip')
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
    from bus6r2 import diagnose
    if args==['--verify']:
        print('KIT_MATCH')
        return 0
    if args:
        return 2
    print('请保持 CP98_BUS6 二维 PCB 标签激活，不切换、不编辑。')
    exe=running()
    if exe:
        result=diagnose(exe,independent=True)
    else:
        result=dict(version='S9.9-R3',status='BLOCKED',reason='NO_UNIQUE_RUNNING_EDITOR',
                    live='NOT_RUN',folder='NOT_RUN',nativeDRC='NOT_RUN',release=False)
    print(result['status'],result.get('reason',''),'DRC',result['nativeDRC'])
    if 'viaAudit' in result:
        v=result['viaAudit']
        print('过孔总数', v['observed'], '严格匹配', v['strict'], '同网络同坐标', v['overlap']['netXY'])
        print('现场孔径与外径 (mil)', v['observedSizes']['common'])
    print('严格比对',result.get('strict','NOT_RUN'),'源码',result.get('source','NOT_RUN'))
    if result.get('precision'):
        print('源码精度分析',result['precision']['classification'])
    print('文件夹',result['folder'],'原生 DRC',result['nativeDRC'])
    print('回传文件',save(result))
    return 0 if result['status']=='BUS6_FIELDS_AND_DRC_MATCH' else 2


if __name__=='__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print('KIT_OR_OUTPUT_ERROR 请完整解压到可写目录，确保 Python 可用。')
        sys.exit(2)
