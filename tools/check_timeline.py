"""Check the published index, optionally against an independently held Git repository."""
from pathlib import Path
import csv, subprocess, sys, datetime

def check(condition):
    if not condition:
        raise ValueError("timeline mismatch")

with (Path(__file__).resolve().parents[1]/'docs/local-timeline.csv').open(encoding='utf-8', newline='') as f:
    rows = list(csv.reader(f))[1:]
check(len(rows)==57 and rows[55][1].startswith('bad3ee7') and rows[56][1].startswith('5f51fe0'))
seen = set()
for i, row in enumerate(rows, 1):
    check(len(row)==9 and row[0]==str(i) and row[1] not in seen)
    check(set(row[2].split())<=seen and (bool(row[2]) == (i>1)))
    check(datetime.datetime.fromisoformat(row[4]) == datetime.datetime.fromisoformat(row[5]))
    check(row[6]=='N')
    seen.add(row[1])
if len(sys.argv)>1:
    cmd=['git','-C',sys.argv[1]]
    args=['log','--reverse','--topo-order','--format=%H%x09%P%x09%T%x09%aI%x09%cI%x09%G?%x09%s',rows[-1][1]]
    actual=subprocess.check_output(cmd+args).decode().splitlines()
    check([r[1:8] for r in rows]==[line.split('\t') for line in actual])
    print('LOCAL_OBJECTS_MATCH 56+1')
else:
    print('INDEX_ONLY 56+1')
