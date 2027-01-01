from pathlib import Path
import csv,sys,tempfile,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from part_review import grouped,records,inspect,HEAD
from collections import Counter
if not __debug__:raise SystemExit(2)
rows=list(records(Path(sys.argv[1])))
assert Counter(r[2] for r in rows)=={'CANDIDATE':45,'NEEDS_SPEC':6,'LIFECYCLE_HOLD':2}
groups=list(csv.reader(grouped(Path(sys.argv[1])).decode('utf-8-sig').splitlines()))[1:]
assert sum(int(g[-2]) for g in groups)==53
assert len({g[1] for g in groups if g[0]=='CANDIDATE'})==22
assert all(not g[1] for g in groups if g[0]=='NEEDS_SPEC')
with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    assert len(inspect(d,rows)['open'])==53
    # Synthetic bytes only exercise the document binding, never an approval.
    content=b'%PDF-1.4\n'+b'TEST ONLY\n'*35+b'%%EOF'
    (d/'test.pdf').write_bytes(content)
    proof=['test.pdf',hashlib.sha256(content).hexdigest(),'3','已核','已核','已核','TEST','2026-01-01']
    def check(which='CANDIDATE',invalid=False,change=None,missing=False):
        table=[row+['']*8 for row in rows]
        r=next(r for r in table if r[2]==which);r[5:]=proof
        if change:r[change[0]]=change[1]
        if missing:table.pop()
        with (d/'review.csv').open('w',encoding='utf-8-sig',newline='') as fp:
            csv.writer(fp).writerows([HEAD]+table)
        try:a=inspect(d,rows)
        except ValueError:
            assert invalid;return
        assert not invalid and len(a['registered'])==1 and not a['approvedForPurchase'] and len(a['open'])==52
    check()
    for kind in ('NEEDS_SPEC','LIFECYCLE_HOLD'):check(kind,True)
    for change in [(4,'C123'),(5,'../test.pdf'),(6,'0'*64),(7,''),(9,'否'),(11,''),(11,'待签收'),(11,'unknown'),(12,'2099-12-31')]:
        check(invalid=True,change=change)
    check(invalid=True,missing=True)
print('53 rows, 1 synthetic evidence registration, 12 invalid inputs rejected, no approval')
