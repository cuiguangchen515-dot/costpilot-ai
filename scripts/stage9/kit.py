"""Copied to the portable package root as run.py. No remote output or uploads."""
import hashlib,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def verify():
    lines=(ROOT/'SHA256SUMS.txt').read_text('utf-8').splitlines()
    names=set()
    for row in lines:
        hexdigest,n=row.split('  ',1)
        p=ROOT/n
        if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=hexdigest:
            raise SystemExit('BLOCKED digest '+n)
        names.add(n)
    actual={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file() and
            p.relative_to(ROOT).parts[0]!='results' and p.name!='SHA256SUMS.txt' and '__pycache__' not in p.parts}
    if actual!=names:raise SystemExit('BLOCKED unexpected package file. Keep all outputs in results/.')
    print('MATCH',len(lines),'release=false',flush=True)

def execute(*args,cwd=ROOT):
    rc=subprocess.call([sys.executable,'-X','utf8','-B',*args],cwd=cwd)
    if rc:raise SystemExit(rc)

if __name__=='__main__':
    os.chdir(ROOT)
    verify()
    cmd=sys.argv[1:] or ['serve']
    live=cmd==['serve','--allow-paid-deepseek']
    if not live:
        for k in ('DEEPSEEK_API_KEY','DEEPSEEK_MODEL','COSTPILOT_ALLOW_LIVE','COSTPILOT_TUNNEL_PORT'):
            os.environ.pop(k,None)
    os.environ.pop('COSTPILOT_PRICE_BOOK',None)
    if cmd==['verify']:sys.exit(0)
    if cmd==['offline']:
        execute('-m','unittest','discover','-s','tests',cwd=ROOT/'brain')
        print('OFFLINE_TESTS_OK release=false')
    elif cmd==['serve'] or live:
        if live:
            sys.path.insert(0,str(ROOT/'brain'))
            from studio import enabled
            if not enabled():raise SystemExit('BLOCKED live configuration incomplete')
        execute('brain/serve_studio.py')
    elif cmd==['browser']:
        execute('scripts/stage9/browser.py','--out','results/mock')
    elif cmd==['review']:
        execute('scripts/stage9/review.py','results/mock')
    elif cmd==['review-live']:
        execute('scripts/stage9/review.py','results/live','--live')
    else:raise SystemExit('verify | offline | serve | browser | review | review-live')
