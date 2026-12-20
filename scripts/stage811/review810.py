"""Reproduce the S8.10 file checks. This cannot establish DRC or UI actions."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage810'))
from web810 import batch,NAMES
kit,raw=map(Path,sys.argv[1:])
r=batch(kit,raw)
if r!=json.loads((raw/'check.json').read_text(encoding='utf-8')):
    raise SystemExit('RETURN_REPORT_DIFF')
totals=[0]*6
for name in NAMES:
    row=r['groups'][name]
    if row['issues'] or row['decision']!='FILES_MATCH_PENDING_DRC_REVIEW':
        raise SystemExit(name+' BLOCKED')
    geo=row['after']['geometry']
    nums=[geo[k] for k in ('parts','pins','segments','vias','fills')]+[row['after']['preserved']]
    totals=[a+b for a,b in zip(totals,nums)]
    print(name,*nums)
print('parts, pins, tracks, vias, fills, preserved',*totals)
print('16 FILES MATCH. UI actions and DRC require separate review. release=false')
