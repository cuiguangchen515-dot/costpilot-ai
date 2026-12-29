"""Assemble a private, offline Muse kit from this branch and four reviewed sample folders."""
from pathlib import Path
from pack_c1 import ROOT,build
from verify15 import audit
import sys,json

def package(dest,folder,bundle):
    rows=audit(folder)
    if rows!=json.loads((folder/'targets.json').read_bytes()):
        raise ValueError('TARGETS')
    files={'source/CostPilot_S15.bundle':bundle,'samples15/targets.json':folder/'targets.json',
           'frontend/src/studio/parts14.json':ROOT/'frontend/src/studio/parts14.json'}
    for row in rows:
        case=row['case']
        report=folder/case/'report.json'
        data=json.loads(report.read_bytes())
        files['samples15/'+case+'/report.json']=report
        for t in data['trace']:
            if 'file' in t:
                if Path(t['file']).name!=t['file'] or not t['file'].endswith('.epro2'):
                    raise ValueError('BAD_PATH')
                files['samples15/'+case+'/'+t['file']]=folder/case/t['file']
    build(dest,'S13_S14_S15',files)

if __name__=='__main__':
    package(*(Path(x).resolve() for x in sys.argv[1:]))
