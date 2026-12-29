"""Reconcile the fixed local test samples. No native pass inheritance."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(ROOT/'scripts/stage9')]
from check_rc1_native import offline,project,need
import quality,engineering as e,core_tools as c
from zones14 import anchors
from channels14 import filters

def audit(folder):
    summary=[]
    for case,n in [('rc',20),('bus',6),('node',12),('adc',12)]:
        src=folder/case
        report=json.loads((src/'report.json').read_bytes())
        need(report['case']==case and len(report['trace'])==n and report['status']=='OFFLINE_PASS'
             and report['release'] is False and report['nativeDRC']=='NOT_RUN'
             and report['verifiedSavingsCNY'] is None,'STATUS')
        archives={p.name:p for p in src.glob('*.epro2')}
        expected={x['file']:x['sha256'] for x in report['trace'] if x.get('file')}
        need({k:project(p) for k,p in archives.items()}==expected,'DIGEST')
        base=e.one(p for name,p in archives.items() if name.startswith('CPAI1_'))
        pins=c.pin_map(c.bridge.pcb_of(c.docs(base)))
        path=archives[report['sameNominal'] if case=='rc' else report['nativeSample']]
        grade=quality.assess(path)
        need(grade['decision']=='GEOMETRY_OK' and not grade['issues'],'GRADE')
        counts=c.audit(path,pins)
        doc=c.docs(path)
        if case=='rc':
            need(e.metric(doc,'RC')['value']==1061.033 and e.triple(e.slot(doc,'C1')[0])==e.c5_part(),'PART')
            need(report['priceMissing']['candidate']['lineDelta'] is None and
                 report['simulationOnly']['candidate']['lineDelta']=='0.00','QUOTE')
            need(e.metric(c.docs(archives[report['dualChange']]),'RC')['value']==156.034,'RC_EDIT')
        if case=='bus':
            need(len(anchors(doc)[1])==49 and counts['vias']==33 and len(report['zones']['groups'])==6,'STUBS')
        if case in ('adc','node'):
            need(filters(doc)==report['filters'] and [r['supplier'] for r in filters(doc)]==
                 ['C2170129']*4+['UNBOUND']*3+['C57112'],'CHANNEL')
        summary.append(dict(case=case,file=path.name,sha256=project(path),counts=counts,
                      score=grade['score'],nativeDRC='NOT_RUN',release=False))
    return summary
if __name__=='__main__':
    sys.addaudithook(offline)
    root=ROOT/'samples15'
    rows=audit(root)
    need(rows==json.loads((root/'targets.json').read_bytes()),'TARGETS')
    for row in rows:print(row['file'],row['counts']['pins'],'pins',row['score'],'points')
    print('SAMPLES_MATCH nativeDRC=NOT_RUN release=false')
