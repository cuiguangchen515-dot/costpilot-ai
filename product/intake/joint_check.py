"""One pass on an untouched extracted review kit. No network or automatic sign-off."""
import hashlib, os, sys, subprocess, json, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
def verify():
    lines = (HERE/'SHA256SUMS.txt').read_text('utf8').splitlines()
    seen = set()
    for line in lines:
        h, name = line.split('  ', 1)
        p = HERE/name
        if name in seen or p.is_symlink() or not p.resolve().is_relative_to(HERE):
            raise ValueError(name)
        seen.add(name)
        if hashlib.sha256(p.read_bytes()).hexdigest() != h:
            raise ValueError(name)
    if any(p.name not in seen for p in HERE.glob('*.py')):
        raise ValueError('Unexpected Python file')
    if {p.relative_to(HERE).as_posix() for p in (HERE/'CostPilot').rglob('*') if p.is_file()} != {
            name for name in seen if name.startswith('CostPilot/')}:
        raise ValueError('Runtime contents changed')
    return len(seen)

def main():
    if sys.version_info < (3,11) or not __debug__:
        raise SystemExit('Use Python 3.11+ without -O')
    count = verify()
    out = Path(tempfile.mkdtemp(prefix='Replay-',dir=HERE))
    print('File manifest MATCH',count, out.name, flush=True)
    jobs = [
        ('install.py',),
        ('CostPilot/start.py','--check'),
        ('test_aht20.py','CostPilot','-v'),
        ('test_part_review.py','CostPilot'),
        ('test_stock.py','CostPilot','-v'),
        ('test_quote_desk.py',),
        ('test_rc_quote.py',),
        ('switch_rehearsal.py',out/'switch.zip'),
        ('review_flow.py',out/'divider.zip','--require-spice'),
        ('test_custom.py','CostPilot','-v'),
        ('test_delivery.py','CostPilot','-v'),
        ('test_modules.py','CostPilot',out/'modules')]
    env = {k:v for k,v in os.environ.items() if k.upper() in
           'SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC USERPROFILE TEMP TMP PATH PATHEXT HOME TMPDIR LANG LC_ALL NGSPICE_BIN LOCALAPPDATA APPDATA'.split()}
    env['COSTPILOT_ALLOW_LIVE']='0'
    summary = dict(manifest=count, tests={}, softwarePass=False, release=False, verifiedSavings=None,
                   procurement='NOT_APPROVED',native='NOT_RUN',customer='NOT_RUN')
    for script,*args in jobs:
        print('Running',script,flush=True)
        with (out/(Path(script).name+'.log')).open('xb') as log:
            try:
                rc = subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',script,*args],
                    cwd=HERE,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=2400).returncode
            except (OSError,subprocess.TimeoutExpired) as exc:
                log.write(str(exc).encode('utf8'))
                rc = -1
        summary['tests'][script]=rc
        print(script,rc,flush=True)
        summary['softwarePass']=len(summary['tests'])==len(jobs) and not any(summary['tests'].values())
        (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
        if rc and script=='install.py':
            break
    print('softwarePass',summary['softwarePass'],'release=false')
    return int(not summary['softwarePass'])

if __name__=='__main__':
    sys.exit(main())
