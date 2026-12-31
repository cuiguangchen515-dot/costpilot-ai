"""Run against a fresh kit with its original blank input forms."""
from pathlib import Path
import hashlib, os, subprocess, sys
here=Path(__file__).resolve().parent
def main():
    if not __debug__ or sys.version_info<(3,11):raise SystemExit('Use Python 3.11+ without -O')
    seen=set()
    for line in (here/'SHA256SUMS.txt').read_text('utf8').splitlines():
        h,k=line.split('  ',1)
        p=here/k
        if (k in seen or p.is_symlink() or not p.resolve().is_relative_to(here) or
            hashlib.sha256(p.read_bytes()).hexdigest()!=h):raise SystemExit('File mismatch: '+k)
        seen.add(k)
    for p in here.rglob('*'):
        if p.is_file() and p.relative_to(here).as_posix() not in seen|{'SHA256SUMS.txt'}:
            raise SystemExit('Use a fresh, unmodified test kit: '+p.name)
    print('MATCH',len(seen),'files',flush=True)
    env={k:v for k,v in os.environ.items() if k.upper() in
         'SYSTEMROOT WINDIR SYSTEMDRIVE COMSPEC USERPROFILE TEMP TMP PATH PATHEXT HOME TMPDIR LANG LC_ALL'.split()}
    for task in [('test_procurement.py','-v'),('test_stock.py','CostPilot'),('test_part_review.py','CostPilot'),
                 ('test_quote_desk.py',),('test_rc_quote.py',)]:
        subprocess.run([sys.executable,'-I','-B','-S','-X','utf8',*task],cwd=here,env=env,check=True,timeout=300)
    print('PASS sourcing checks | synthetic only | release=false')
if __name__=='__main__':main()
