"""One local run for the untouched demo, excluding private customer/supplier inputs."""
from pathlib import Path
import json,os,re,shutil,subprocess,sys,tempfile,zipfile,hashlib
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import check_sourcing as guard

def clean_log(raw,scratch,out):
    text=raw.decode('utf8','replace')
    for path,tag in [(scratch,'<TEMP>'),(out,'<OUTPUT>'),(here,'<KIT>'),(Path.home(),'<HOME>')]:
        for value in (str(path),str(Path(path).resolve())):
            text=re.sub(re.escape(value),tag,text,flags=re.I)
    return text.encode('utf8')

def plan_jobs(out,scratch):
    jobs=[('install.py',),('test_rc_live.py',),
          ('release_preview.py','CostPilot',Path(scratch)/'wheel-audit'),
          ('test_custom.py','CostPilot','-v'),('test_routes_active.py','CostPilot'),
          ('test_modules.py','CostPilot',Path(scratch)/'module-negative','--only','negative'),
          ('test_supply_matrix.py','CostPilot',out/'supply.json'),('four_checks.py',),('test_route_failures.py','CostPilot'),
          ('CostPilot/start.py','--check'),('test_aht20.py','CostPilot','-v'),('test_finish_review.py','-v'),
          *guard.TASKS,('switch_rehearsal.py',out/'switch.zip'),
          ('review_flow.py',out/'divider.zip','--require-spice'),('finish_review.py',)]
    return jobs

def spice_path():
    explicit=os.environ.get('NGSPICE_BIN')
    if explicit:
        path=Path(explicit)
        return str(path) if path.is_absolute() and path.is_file() else None
    local=Path.home()/'.costpilot-tools/ngspice-env/Library/bin/ngspice_con.exe'
    if local.is_file():return str(local)
    for name in ('ngspice_con','ngspice'):
        p=shutil.which(name)
        if p and Path(p).is_absolute():return p

def main():
    guard.require(__debug__ and sys.version_info>=(3,11),'Use Python 3.11+ without -O')
    seen=guard.verify()
    h=hashlib.sha256()
    for k in sorted(seen):
        if k.startswith(('RFQ/','RFQ_RC/','Inbox/','Parts/')):h.update((here/k).read_bytes())
    guard.require(h.hexdigest()==guard.BLANK,'Blank kit required')
    out=Path(tempfile.mkdtemp(prefix='CostPilot-Check-',dir=here.parent))
    env={k:v for k,v in os.environ.items() if k.upper() in
         'SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC USERPROFILE PATH PATHEXT HOME LANG LC_ALL NGSPICE_BIN'.split()}
    summary=dict(softwarePass=False,release=False,verifiedSavings=None,customer='NOT_STARTED',tests={},
                 manifestSHA256=guard.sha((here/'SHA256SUMS.txt').read_bytes()))
    with tempfile.TemporaryDirectory(prefix='cp-') as scratch:
        jobs=plan_jobs(out,scratch)
        env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',VSCMD_SKIP_SENDTELEMETRY='1')
        spice=spice_path()
        if spice:env['NGSPICE_BIN']=spice
        env.update({k:scratch for k in ('TMP','TEMP','TMPDIR')})
        # Work on a separate copy to keep both the issued kit and the return folder clean.
        kit=Path(scratch)/'app'
        for k,digest in seen.items():
            dest=kit/k
            dest.parent.mkdir(parents=True,exist_ok=True)
            data=(here/k).read_bytes()
            guard.require(guard.sha(data)==digest,'Changed file '+k)
            dest.write_bytes(data)
        for job in jobs:
            print(job[0],flush=True)
            try:
                run=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','offline_job.py',*job],cwd=kit,env=env,
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=900)
                log=clean_log(run.stdout,scratch,out)
                (out/(Path(job[0]).name+'.log')).write_bytes(log)
                rc=run.returncode
            except (subprocess.TimeoutExpired,OSError) as exc:
                partial=getattr(exc,'stdout',None) or b''
                message=partial+b'\n'+type(exc).__name__.encode()+b': '+str(exc).encode('utf8')
                (out/(Path(job[0]).name+'.log')).write_bytes(clean_log(message,scratch,out))
                rc=-1
            summary['tests'][job[0]]=rc
            print('exit',rc,flush=True)
            if rc and job[0]=='install.py':break
        summary['failedTasks']=[job[0] for job in jobs if summary['tests'].get(job[0])!=(
            2 if job[0]=='finish_review.py' else 0)]
        expected=not summary['failedTasks']
        reports=list(kit.glob('Joint-*/summary.json'))
        if len(reports)==1:
            detail=json.loads(reports[0].read_bytes())
            checks=detail['checks']
            (out/'joint.json').write_bytes(reports[0].read_bytes())
            summary['softwarePass']=expected and checks['procurement'].get('open')==47 and (
                checks['procurement'].get('status')=='INCOMPLETE'
                and checks['procurement'].get('verifiedSavings','missing') is None
                and checks['procurement'].get('approvedForPurchase') is False
                and detail.get('release') is False and detail.get('merge') is False and
                checks['native'].get('status')=='MISSING' and checks['customer'].get('status')=='MISSING'
                and checks['mixed'].get('layout')=='MATCH' and checks['mixed'].get('status')=='PARTIAL'
                and checks['transient'].get('nominal',{}).get('status')=='PASS')
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    files=[p for p in out.iterdir() if p.is_file() and p.suffix in ('.log','.json')]
    result=out/'Muse_return_Offline.zip'
    with zipfile.ZipFile(result,'x',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,p.name)
    print(result,'softwarePass=',summary['softwarePass'],'release=false')
    return 0 if summary['softwarePass'] else 1
if __name__=='__main__':sys.exit(main())
