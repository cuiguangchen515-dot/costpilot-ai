"""Build the private S25–27 test kit."""
from pathlib import Path
import hashlib
import json
import sys
from accept27 import CASES, need
from pack_c1 import ROOT,build


def pack(dest,base,bundle,preview):
    index=ROOT/'evidence99/targets27.json'
    rows=json.loads(index.read_bytes())
    need(len(rows)==len(CASES) and {r['case'].lower() for r in rows}==set(CASES),'CASES')
    files={'samples27/targets.json':index,'source/CostPilot_S27.bundle':bundle,
           'CostPilot_S27_Review.html':preview}
    for row in rows:
        k=row['case'].lower()
        report=base/k/'report.json'
        item=json.loads(report.read_bytes())
        need(row['file']==k+'/'+item['project']['file'],'NAME')
        files['samples27/'+k+'/report.json']=report
        for key,name in [('input','native/'+k+'.epro2'),('sha256',row['file'])]:
            p=base/name
            need(hashlib.sha256(p.read_bytes()).hexdigest()==row[key],'DIGEST')
            files['samples27/'+name]=p
    for name in ('parts14.json','receipt21.ts','lot18.ts','review24.ts','split26.ts'):
        files['frontend/src/studio/'+name]=ROOT/'frontend/src/studio'/name
    for name in ('test26.mjs','test_receipt21.mjs'):
        files['scripts/stage9/'+name]=ROOT/'scripts/stage9'/name
    build(dest,'S25_S26_S27',files)


if __name__=='__main__':
    pack(*map(Path,sys.argv[1:]))
