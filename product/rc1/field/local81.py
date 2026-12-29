"""Local S81 evidence helper. No network, upload or automatic release decision."""
from pathlib import Path
from datetime import datetime, timezone
import contextlib
import hashlib
import io
import json
import os
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
RC = 'CostPilot_AI_v1.0_RC1_Windows.zip'
PIN = 'bf1f2cfee6bcd9453837b2a554850ede7263e8a0c0556ee12952d6d68873a31f'
LED = '7d4ded971235972f11316fb54240dad5daeb0919f242cc8d9bbc1b26b17614e5'
NATIVE = ('after.epro2','schematic.enet','pcb.enet')
SHOTS = ('launch','stopped','restart','schematic','pcb','schematic_drc','drc1','closed','reopened','drc_after')
OLD = {'f700c2290722c17a797598c1067833d7a74a43d0e1fd54169e47d1a278cc1868',
       '837c5982074cac202fc7df2c9536b6a18239258ffca451737fe50fa527f893b2',
       '5045074cbf293624886517ea8a9c4fabe104f3e16e22084ab5ca62705be1f9b2'}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def path(name):
    f=ROOT/name
    if f.resolve()!=f:
        raise ValueError('Linked path rejected: '+name)
    return f

def check_inputs():
    assert sha(path(RC).read_bytes()) == PIN, 'WRONG_CANDIDATE'
    assert sha(path('exports/led.epro2').read_bytes()) == LED, 'WRONG_LED'
    for line in path('SHA256SUMS').read_text('utf8').splitlines():
        h,n=line.split('  ',1)
        assert (ROOT/n).resolve().is_relative_to(ROOT) and sha(path(n).read_bytes())==h,n

def prepare():
    if not path('CostPilot').exists():
        with zipfile.ZipFile(path(RC)) as z:
            z.extractall(ROOT)
    for folder in ('shots','native'):
        path(folder).mkdir(exist_ok=True)
    if not path('notes.txt').exists():
        with path('notes.txt').open('xb') as f:
            f.write(path('notes_template.txt').read_bytes())
    verify81.verify(path('CostPilot'),path('exports'))
    print('已准备。请实际双击 CostPilot\\Start.cmd。嘉立创请导入 exports\\led.epro2。')

def collect():
    files={}
    report=dict(release=False,utc=datetime.now(timezone.utc).isoformat(),os=sys.platform,
                python=sys.version.split()[0],candidate=PIN,led=LED,
                windowsDoubleClick='MANUAL_REVIEW_REQUIRED',drc='MANUAL_REVIEW_REQUIRED',
                airwires='MANUAL_REVIEW_REQUIRED',reopen='MANUAL_REVIEW_REQUIRED')
    for n in NATIVE:
        k='native/'+n
        if path(k).is_file():
            files[k]=path(k).read_bytes()
    report['missingNative']=[n for n in NATIVE if 'native/'+n not in files]
    report['sameBytesAsHistoricalS63']=[n for n,b in files.items() if sha(b) in OLD]
    report['missingShots']=[]
    for name in SHOTS:
        candidates=['shots/'+name+ext for ext in ('.png','.jpg','.jpeg','.pdf')]
        found=[n for n in candidates if path(n).is_file() and path(n).stat().st_size]
        if not found:
            report['missingShots'].append(name)
        for k in found:
            files[k]=path(k).read_bytes()
    if path('notes.txt').is_file():
        files['notes.txt']=path('notes.txt').read_bytes()
    report['notesEdited']=bool(files.get('notes.txt')) and files['notes.txt']!=path('notes_template.txt').read_bytes()
    log=io.StringIO()
    failed=False
    try:
        with contextlib.redirect_stdout(log):
            verify81.verify(path('CostPilot'),path('exports'),None if report['missingNative'] else path('native'))
        report['replay']='MATCH'
        report['nativeStructure']='INCOMPLETE' if report['missingNative'] else 'MATCH'
    except (Exception,SystemExit) as exc:
        failed=True
        report['replay']='CHECK_LOG'
        report['nativeStructure']='NOT_CONFIRMED'
        print('VERIFY FAILED',type(exc).__name__,str(exc)[:300].replace(str(ROOT),'.'),file=log)
    files['verify.log']=log.getvalue().encode()
    report['files']={n:sha(b) for n,b in files.items()}
    files['status.json']=json.dumps(report,indent=2).encode()
    name='S81_local_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.zip'
    with zipfile.ZipFile(path(name),'x',compression=zipfile.ZIP_DEFLATED) as z:
        for k,b in files.items():
            z.writestr(k,b)
    with zipfile.ZipFile(path(name)) as z:
        assert z.testzip() is None and all(z.read(k)==b for k,b in files.items())
    print('已在本地整理',name,'，未上传。请先查看内容并确认已脱敏。')
    print('未找到原生文件',report['missingNative'])
    print('未找到画面',report['missingShots'])
    if not report['notesEdited']:
        print('请填写 notes.txt，并在补齐材料后再次运行。')
    if report['sameBytesAsHistoricalS63']:
        print('存在与历史文件相同的内容，请核实本轮来源',report['sameBytesAsHistoricalS63'])
    print('原生结构',report['nativeStructure'],'。双击、双轮 DRC、飞线、关签重开仍需人工核图。release=false')
    if failed:
        raise SystemExit('核验异常，已保留日志与材料，请查看 verify.log。')

if __name__=='__main__':
    if not __debug__ or sys.version_info<(3,11) or sys.argv[1:] not in (['prepare'],['collect']):
        raise SystemExit('Python 3.11+ without -O: local81.py prepare | collect')
    os.environ.pop('DEEPSEEK_API_KEY',None)
    os.environ['COSTPILOT_ALLOW_LIVE']='0'
    check_inputs()
    sys.path.insert(0,str(ROOT))
    import verify81
    (prepare if sys.argv[1]=='prepare' else collect)()
