"""Package a verified local branch with one browser roundtrip and four V1 targets."""
from pathlib import Path
import json
import sys
from accept21 import audit,snapshot,CASES,ROOT,need
from pack_c1 import build
from record21 import verify
from replay_muse12 import same_design


def package(dest,folder,bundle,browser,preview):
    audit(folder)
    restored=dict(verify(browser))
    data=json.loads(browser.read_bytes())
    need(data['version']==1 and data['book']['mode']=='DEMO' and data['book']['boards']==3,'BROWSER')
    extras={'source/CostPilot_S21.bundle':bundle,'CostPilot_S21_Review.html':preview,
            'samples21/browser/ADC4.json':browser,'scripts/stage9/test_receipt21.mjs':ROOT/'scripts/stage9/test_receipt21.mjs'}
    for rel in ('parts14.json','receipt21.ts','lot18.ts'):
        key='frontend/src/studio/'+rel
        extras[key]=ROOT/key
    targets=[]
    directory=folder/'browser'
    directory.mkdir(exist_ok=True)
    for case in CASES:
        r=json.loads((folder/case/'report.json').read_bytes())
        for name in ('report.json',r['before']['file'],r['after']['file']):
            extras['samples21/'+case+'/'+name]=folder/case/name
        info=r['after']
        rel=case+'/'+info['file']
        if case=='adc4':
            for which,item in [('before',data['pair']),('after',data)]:
                name=item['project']['file']
                path=directory/name
                path.write_bytes(restored[name])
                need(same_design(path,folder/case/r[which]['file']),'BROWSER_DESIGN')
                extras['samples21/browser/'+name]=path
                if which=='after':
                    info=snapshot(path,'ADC',True)
                    rel='browser/'+name
        targets.append(dict(case=case.upper(),file=rel,sha256=info['sha256'],score=info['score'],
                            pins=info['counts']['pins'],nativeDRC='NOT_RUN',release=False))
    frozen=json.loads((ROOT/'evidence99/targets21.json').read_bytes())
    need(targets==frozen,'TARGETS')
    extras['samples21/targets.json']=ROOT/'evidence99/targets21.json'
    build(dest,'S19_S20_S21',extras)


if __name__=='__main__':
    package(*(Path(s).resolve() for s in sys.argv[1:]))
