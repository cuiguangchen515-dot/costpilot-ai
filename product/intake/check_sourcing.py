"""Verify a clean sourcing kit and optionally collect a blank-form replay outside it."""
from pathlib import Path
import hashlib, json, os, subprocess, sys, tempfile, zipfile

HERE=Path(__file__).resolve().parent
BLANK='43b2d59c1170edf63ac08f28481bdd3e04823df140fd2ec60802291aa72943a9'
TASKS=[('test_procurement.py','-v'),('test_stock.py','CostPilot'),('test_part_review.py','CostPilot'),
       ('test_quote_desk.py',),('test_rc_quote.py',)]
OUTPUTS={'index.html','missing.txt','open-items.csv','report.json','review.json','proof.zip'}

def require(condition,message):
    if not condition:raise ValueError(message)

def sha(data):return hashlib.sha256(data).hexdigest()

def redirected(p):
    # Never treat an old log, a script, or an input under Inbox as a fresh log.
    if p.parent!=HERE or p.name!='sourcing.log' or p.is_symlink() or p.stat().st_nlink!=1:
        return False
    for stream in (sys.stdout,sys.stderr):
        try:
            if os.path.samestat(p.stat(),os.fstat(stream.fileno())):return True
        except (OSError,ValueError,AttributeError):
            continue
    return False

def verify():
    manifest=HERE/'SHA256SUMS.txt'
    require(not manifest.is_symlink(),'Invalid manifest path')
    seen={}
    for line in manifest.read_text('utf8').splitlines():
        h,k=line.split('  ',1)
        p=HERE/k
        require(k not in seen and p.is_file() and not p.is_symlink() and
                p.resolve().is_relative_to(HERE) and p.relative_to(HERE).as_posix()==k and
                sha(p.read_bytes())==h,'File mismatch: '+k)
        seen[k]=h
    for p in HERE.rglob('*'):
        require(not p.is_symlink() and p.resolve().is_relative_to(HERE),'Unexpected link: '+p.name)
        if p.is_file() and p!=manifest and p.relative_to(HERE).as_posix() not in seen:
            require(redirected(p),'Use a fresh, unmodified kit. Save logs outside it: '+p.name)
    require(all(k in seen for k in ['check_sourcing.py','procurement.py',*(t[0] for t in TASKS)]),
            'Incomplete manifest')
    return seen

def command(home,task,log=None):
    env={k:v for k,v in os.environ.items() if k.upper() in
         'SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC USERPROFILE TEMP TMP PATH PATHEXT HOME TMPDIR LANG LC_ALL'.split()}
    if log:
        env.update({k:str(home.parent) for k in ("TMP","TEMP","TMPDIR")})
    result=subprocess.run([sys.executable,'-I','-B','-S','-X','utf8',*task],cwd=home,env=env,
                          stdout=log,stderr=subprocess.STDOUT if log else None,timeout=300)
    return result.returncode

def tests(home,log=None):
    for task in TASKS:
        require(command(home,task,log)==0,'Failed: '+task[0])
    print('PASS sourcing checks | synthetic only | release=false',file=log,flush=True)

def replay(seen):
    with tempfile.TemporaryDirectory(prefix='cp-check-') as scratch:
        home=Path(scratch)/'kit'
        blank=hashlib.sha256()
        for k,h in sorted(seen.items()):
            data=(HERE/k).read_bytes()
            require(sha(data)==h,'Input changed: '+k)
            if k.startswith(('RFQ/','RFQ_RC/','Inbox/','Parts/')):blank.update(data)
            dest=home/k
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes(data)
        require(blank.hexdigest()==BLANK,'Only the original blank forms may be replayed')
        files={}
        for name in ('sourcing.log','review.log'):
            path=home.parent/name
            with path.open('x',encoding='utf8') as log:
                if name=='sourcing.log':
                    print('MATCH',len(seen),'files',file=log,flush=True)
                    tests(home,log)
                else:
                    rc=command(home,['procurement.py'],log)
                    require(rc==2,'Expected an incomplete blank review, got '+str(rc))
            data=path.read_bytes().replace(b'\r\n',b'\n')
            for parent in (str(home.parent),str(home.parent.resolve()),tempfile.gettempdir()):
                data=data.replace(parent.encode(),b'<TEMP>')
            files[name]=data
        dirs=list(home.glob('Review-*'))
        require(len(dirs)==1,'Expected one review directory')
        report=dirs[0]
        require({p.name for p in report.iterdir()}==OUTPUTS,'Unexpected review file')
        for k in sorted(OUTPUTS):
            p=report/k
            require(not p.is_symlink() and p.is_file(),'Invalid report entry')
            files['Review/'+k]=p.read_bytes()
        q=json.loads(files['Review/report.json'])
        r=json.loads(files['Review/review.json'])
        require(q==r['quote'] and q['status']=='INCOMPLETE' and len(q['missing'])==47
                and not q['evidence'] and not r['responses'] and q['verifiedSavings'] is None
                and not q['release'] and not r['approvedForPurchase']
                and not r['greenhouse']['register']['registered'],'Unexpected quote state')
        with zipfile.ZipFile(report/'proof.zip') as proof:
            require(proof.namelist()==['quotes.json'] and not json.loads(proof.read('quotes.json'))['offers'],
                    'Expected an empty quote bundle')
        summary=dict(testExit=0,reviewExit=rc,blankReplay=True,verifiedSavings=None,release=False,
                     openItems=47,manifestFiles=len(seen),manifestSHA256=sha((HERE/'SHA256SUMS.txt').read_bytes()),
                     files={k:sha(v) for k,v in files.items()})
        files['summary.json']=json.dumps(summary,indent=2).encode()
        out=Path(tempfile.mkdtemp(prefix='CostPilot-Return-',dir=HERE.parent))/'Muse_return_Sourcing.zip'
        with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items():z.writestr(k,v)
        print('TestExit=0 ReviewExit=2 INCOMPLETE open=47 release=false')
        print(out)

def main():
    require(__debug__ and sys.version_info>=(3,11),'Use Python 3.11+ without -O')
    require(sys.argv[1:] in ([],['--return']),'Usage: check_sourcing.py [--return]')
    seen=verify()
    print('MATCH',len(seen),'files',flush=True)
    if sys.argv[1:]:replay(seen)
    else:tests(HERE)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,subprocess.TimeoutExpired,zipfile.BadZipFile) as exc:
        raise SystemExit('BLOCKED '+str(exc))
