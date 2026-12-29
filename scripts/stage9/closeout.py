"""S9.9 RC1 acceptance. All generated samples are offline, no live editor operations."""
import os
import sys
import json
import hashlib
import tempfile
import base64
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
os.environ.pop('COSTPILOT_PRICE_BOOK',None)
os.environ['COSTPILOT_ALLOW_LIVE']='0'
from flow99 import run,c51,Handler,need
from studio import Studio
import materials99 as mat
from engineering import core,slot,metric
from rc_offers import inspect
import rc_market


def matrix(tmp):
    tests=json.loads((ROOT/'brain'/'demands.json').read_bytes())
    app=Studio()
    results=[]
    for case in tests:
        r=app.respond(dict(op='ask',session='',revision=0,provider='mock',confirmed=False,text=case['text']))
        expected=case['status']
        need(r['status']==('VALID' if expected=='GENERATED' else expected),'INTENT')
        args=dict(session=r['session'],revision=r['revision'])
        gen=app.respond(dict(op='generate',**args))
        line=dict(case=case['case'],text=case['text'],result=expected)
        if expected!='GENERATED':
            need(gen.get('reason')=='VALIDATION_REQUIRED' and 'archive' not in gen,'NEGATIVE')
            if expected=='NEEDS_INPUT':need(sorted(r['missing'])==sorted(case['missing']),'CLARIFY')
        else:
            need(gen['status']=='GENERATED' and gen['nativeDRC']=='NOT_RUN' and
                 r['parameters']==case['parameters'] and gen['release'] is False,'GENERATE')
            need([v['tool'] for v in gen['trace']]==['validate','generate'],'ORDER')
            state=app.respond(dict(op='inspect',**args))
            board=state['graph']
            review=board['materials']
            path=tmp/gen['file']
            content=base64.b64decode(gen['archive'],validate=True)
            need(hashlib.sha256(content).hexdigest()==gen['sha256']==state['sha256'],'DIGEST')
            path.write_bytes(content)
            doc=core.docs(path)
            pc=core.bridge.pcb_of(doc)
            pins=core.pin_map(pc)
            need({ref+'.'+k:v for ref,row in board['parts'].items() for k,v in row['pins'].items()}==pins,'PIN_MAP')
            need({row['ref'] for row in review['rows']}==set(board['parts']) and
                 len(review['rows'])==gen['counts']['parts'] and len(pins)==gen['counts']['pins'],'BOM')
            for row in review['rows']:
                attrs=slot(doc,row['ref'])[0]
                need(attrs['Value']==row['model'] and attrs['Supplier']==(row['supplier'] or 'UNBOUND'),'PART')
            prices=app.respond(dict(op='quote',count=3,**args))
            need(prices['status']=='QUOTE_INCOMPLETE' and all(x['totalCNY'] is None for x in prices.get('rows',[])),'NO_PRICE')
            line.update(parameters=r['parameters'],counts=gen['counts'],unbound=len(review['unbound']),
                        nativeDRC='NOT_RUN',quality=gen['quality'].get('decision'),quote=prices['status'])
            if case['case']=='02':
                need(review['reference']['case']=='C3A','BASE_REFERENCE')
                need(len(review['connectors'])==2 and all(x['fit']['dimensionMatch'] and x['binding']=='UNBOUND'
                     for x in review['connectors']),'CANDIDATE')
                p=app.respond(dict(op='preview',text='把 C1 换成 C0603C153K1RACTU',version=0,**args))
                changed=app.respond(dict(op='apply',ticket=p['ticket'],version=0,**args))
                ref=changed['graph']['materials']['reference']
                need(ref['case']=='C5' and ref['nativeDRCInherited'] is False,'C5_REFERENCE')
                need(app.respond(dict(op='undo',version=1,**args))['archive']==gen['archive'],'UNDO')
        results.append(line)
    need(len(results)==10,'MATRIX')
    return results


def verify():
    c51(ROOT/'results'/'c5')
    proof=ROOT/'results'/'c4'/'proof'
    source=inspect(ROOT/'refs99'/'CP99_C3A_RC.epro2')
    observed=rc_market.screen(source,proof,3)
    need(observed['verifiedSavingsCNY'] is None and observed['status']=='BLOCKED','COST_BOUNDARY')
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        cases=matrix(tmp)
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:run(tmp/'fresh',server.server_port,c5=True)
            finally:server.shutdown()
        flow=json.loads((tmp/'fresh/flow.json').read_bytes())
        fresh=core.docs(tmp/'fresh/native-input'/flow['edited'])
        parts=mat.inspect(fresh,'RC')
        need(parts['reference']['case']=='C5' and metric(fresh,'RC')['value']==1061.033,'RC_COMPARE')
        need(flow['archiveUndo']==flow['quoteUndo']=='MATCH','UNDO')
        r1=mat.evaluate_lot(parts['observation'],3)
        need(r1['minimumQty']==100 and r1['minimumLotCNY']=='5.7400','OBSERVED_LOT')
        report=dict(version='S9.9-RC1',release=False,software='OFFLINE_MATCH',cases=cases,
                    verifiedNative='C5_ARCHIVE_ONLY',reviewedDRC=[0,0],newProjectDRC='NOT_RUN',
                    materials=parts,r1=r1,sourceDate=observed['date'],
                    flowChecks=dict(archiveUndo=flow['archiveUndo'],quoteUndo=flow['quoteUndo'],
                                    cutoffHz=metric(fresh,'RC')['value'],editedSha256=hashlib.sha256(
                                    (tmp/'fresh/native-input'/flow['edited']).read_bytes()).hexdigest()),verifiedSavingsCNY=None,
                    realQuote='INCOMPLETE',R42='PCB_STILL_OPEN',provider='mock')
        print(json.dumps(report,ensure_ascii=False,indent=2))
        print('OFFLINE_MATCH 10/10 C5_REFERENCE_MATCH REAL_QUOTE_INCOMPLETE release=false')
        return report


if __name__=='__main__':verify()
