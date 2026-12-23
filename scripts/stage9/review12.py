"""Read-only control/copy audit for the frozen Muse sample set. No server or subprocess."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import core_tools as c
import bus_layout,quality,compare12,engineering as eng
from review_r42 import reviewed_v2
from rc_offers import require

def audit(samples):
    results=[]
    for family,params in c.CATALOG.items():
        for q in params:
            key=family+str(q.get('layers',''))
            base=samples/('CPAI1_'+key+'_control.epro2')
            paths=list(samples.glob('CP10_'+key+'_*.epro2'))
            require(len(paths)==int(quality.assess(base)['decision']!='GEOMETRY_OK'),'COPY_COUNT')
            final=paths[0] if paths else base
            source=c.bridge.pcb_of(c.docs(base))
            target=c.bridge.pcb_of(c.docs(final))
            counts=c.audit(final,c.pin_map(source))
            grade=quality.assess(final)
            require(grade['decision']=='GEOMETRY_OK' and not grade['issues'] and
                    not bus_layout.projections(target),'READBACK_'+key)
            if family!='BUS':
                for k in ('COMPONENT','PAD_NET','LINE','VIA','POUR','POLY'):
                    require(c.items(source,k)==c.items(target,k),'COPPER_DRIFT_'+key)
            results.append(dict(profile=key,base=base.name,file=final.name,sha256=c.bridge.sha(final),
                before=quality.assess(base)['score'],after=grade['score'],counts=counts,
                overlapsBefore=bus_layout.projections(source),overlapsAfter=bus_layout.projections(target)))
    require(len(results)==12,'PROFILES')
    combos=[]
    for layers in (4,6):
        ref=samples/('CPAI1_NODE'+str(layers)+'_control.epro2')
        pins=c.pin_map(c.bridge.pcb_of(c.docs(ref)))
        outputs=list(samples.glob('CP11_NODE'+str(layers)+'_*.epro2'))
        require(len(outputs)==2,'NODE_COUNT')
        for copy in sorted(outputs):
            counts=c.audit(copy,pins)
            require(quality.assess(copy)['decision']=='GEOMETRY_OK' and
                    not bus_layout.projections(c.bridge.pcb_of(c.docs(copy))),'NODE')
            combos.append(dict(file=copy.name,sha256=c.bridge.sha(copy),layers=layers,counts=counts))
    flow=json.loads((samples/'RC_flow.json').read_bytes())
    a,b=(samples/flow[k] for k in ('original','edited'))
    plan=flow['plan']
    require(plan['source']==c.bridge.sha(a) and plan['target']==c.bridge.sha(b),'RC_HASH')
    first,last=map(c.docs,(a,b))
    c.audit(b,c.pin_map(c.bridge.pcb_of(first)))
    for step in plan['steps']:
        require(eng.triple(eng.slot(first,step['ref'])[0])==step['old'] and
                eng.triple(eng.slot(last,step['ref'])[0])==step['new'],'RC_PART')
    require(plan['before']==eng.metric(first,'RC') and plan['after']==eng.metric(last,'RC')
            and flow['quoteUndo']==flow['archiveUndo']=='MATCH' and flow['actual']=='QUOTE_INCOMPLETE','RC_FLOW')
    return dict(status='SAMPLE_READBACK_MATCH',profiles=results,combinations=combos,
        rc=dict(original=a.name,edited=b.name,before=plan['before'],after=plan['after'],equivalent=False),
        pricing=compare12.compare(),nativeDRC='NOT_RUN',release=False,muse='PENDING')

if __name__=='__main__':
    folder=ROOT/'samples12'
    require(reviewed_v2(ROOT/'evidence99/Muse_return_S9_R42_Web_v2.zip')==
            json.loads((ROOT/'evidence99/r42_web_v2.json').read_bytes()),'S9')
    result=audit(folder)
    require(result==json.loads((folder/'review.json').read_bytes()),'SAMPLE_REPORT')
    print('MATCH S9 v2 + 12 profiles + 4 NODE copies + RC batch. nativeDRC=NOT_RUN release=false')
