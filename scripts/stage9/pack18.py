"""Build one S16-S18 offline kit. Run from a clean source checkout with compiled web/."""
import json
import sys
from pathlib import Path
from pack_c1 import ROOT, build
from accept18 import audit, CASES


def package(dest,folder,bundle,preview):
    audit(folder)
    files={'source/CostPilot_S18.bundle':bundle,
           'CostPilot_S18_Review.html':preview,
           'frontend/src/studio/parts14.json':ROOT/'frontend/src/studio/parts14.json',
           'samples18/targets.json':ROOT/'evidence99/targets18.json',
           'samples18/cost_tests.json':ROOT/'evidence99/lot18.json'}
    for key in CASES:
        report=folder/key/'report.json'
        files['samples18/'+key+'/report.json']=report
        for row in json.loads(report.read_bytes())['projects']:
            files['samples18/'+key+'/'+row['file']]=folder/key/row['file']
    import hashlib
    for row in json.loads(files['samples18/targets.json'].read_bytes()):
        name='samples18/'+row['file']
        if hashlib.sha256(files[name].read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('FROZEN_TARGET')
    build(dest,'S16_S17_S18',files)


if __name__=='__main__':
    package(*(Path(s).resolve() for s in sys.argv[1:]))
