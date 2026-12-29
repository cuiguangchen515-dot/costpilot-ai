"""Exercise the workbench API locally and freeze a single RC edit for native inspection."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys
import threading
from http.server import ThreadingHTTPServer

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
LIVE=(__name__=='__main__' and sys.argv[1:]==['--confirm-deepseek'])
if __name__=='__main__':
    os.environ.pop('COSTPILOT_PRICE_BOOK',None)
    if not LIVE:
        for name in ('DEEPSEEK_API_KEY','COSTPILOT_ALLOW_LIVE'):
            os.environ.pop(name,None)
from serve_studio import Handler
from studio import geometry
from engineering import slot,core,triple,c5_part,C5_MPN,verify_edit,metric
from folder98 import need


def verify_baseline(path, generated):
    """Permit only the native project name fields to change from the C3A reference."""
    import rc_sheet
    import rc_offers
    frozen=ROOT/'refs99'/'CP99_C3A_RC.epro2'
    need(hashlib.sha256(frozen.read_bytes()).hexdigest()==rc_offers.C3A,'RC_REFERENCE')
    reference=core.docs(frozen)
    rc_sheet.audit(reference)
    for (kind,_),rows in reference.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            for _,meta in core.items(rows,'META'):
                need(meta['title']==frozen.stem,'RC_TITLE')
                meta['title']=path.stem
    rc_sheet.stamp(reference,path.stem)
    need(reference==generated,'RC_BASELINE_DRIFT')
    return dict(referenceSha256=rc_offers.C3A, status='MATCH_AFTER_TITLE',
                records=sum(map(len,reference.values())),nativeDRCInherited=False)


def run(out,port,live=False,*,c5=False):
    if out.exists():raise FileExistsError('Use a new output directory')
    if live:
        from studio import enabled
        need(enabled(),'LIVE_DISABLED')
    client=http.client.HTTPConnection('127.0.0.1',port,timeout=125)
    for target in ['/','/studio.js','/studio.css']:
        client.request('GET',target)
        response=client.getresponse()
        need(response.status==200 and response.read(),'STATIC')
    context=dict(session='',revision=0)
    def send(op,**kw):
        client.request('POST','/api/studio',json.dumps(dict(context,op=op,**kw)),
            {'Origin':f'http://127.0.0.1:{port}','X-CostPilot':'s9','Content-Type':'application/json'})
        res=client.getresponse()
        payload=json.loads(res.read())
        need(res.status==200 and payload.get('release') is False,op)
        if 'session' in payload:
            for k in context:context[k]=payload[k]
        return payload

    def unpack(record):
        blob=base64.b64decode(record['archive'],validate=True)
        need(hashlib.sha256(blob).hexdigest()==record['sha256'] and record['nativeDRC']=='NOT_RUN','ARCHIVE')
        return blob

    text=json.loads((ROOT/'brain/demands.json').read_bytes())[1]['text']
    provider='deepseek' if live else 'mock'
    request=send('ask',text=text,provider=provider,confirmed=live)
    need(request['status']=='VALID' and request.get('provider')==provider and
         request['parameters']==dict(id='RC',hz=1060,width=27,height=16),'VALIDATE_RC')
    project=send('generate')
    original=unpack(project)
    price=send('demo',count=3)
    need(price['status']=='ESTIMATED','BASE_COST')
    baseline=send('inspect')
    need(unpack(baseline)==original,'INITIAL_READBACK')
    command='把 C1 换成 '+C5_MPN if c5 else '把 R1 改为 68 kΩ'
    ref='C1' if c5 else 'R1'
    plan=send('preview',text=command,version=0)
    need(plan['status']=='PREVIEW' and plan['plan']['impact']['nets']==(['GND','OUT'] if c5 else ['IN','OUT']),'PREVIEW')
    changed=send('apply',version=0,ticket=plan['ticket'])
    edited=unpack(changed)
    need(changed['status']=='APPLIED' and changed['sha256']==plan['plan']['target'],'APPLY')
    def reprice(record,demo):
        return send('reprice',count=3,version=record['version'],sha256=record['sha256'],demo=demo)
    costs=reprice(changed,True)
    missing=reprice(changed,False)
    if c5:
        change,=costs['editQuote']['changes']
        need(change['ref']=='C1' and change['next']==c5_part() and
             change['old']['Nominal']==change['next']['Nominal']=='15n','C5_BOM')
        need(all(any(x['refs']==['C1'] and x['supplier']==c5_part()['Supplier'] and
                     x['mpn']==C5_MPN for x in r['lines']) for r in costs['rows']),'C5_PRICE_BOM')
        need(plan['plan']['candidate']['allowPurchase'] is False and
             plan['plan']['before']==plan['plan']['after'] and
             plan['plan']['before']['value']==1061.033,'C5_TARGET')
    need(costs['editQuote']['sha256']==changed['sha256'] and
         [r['deltaCNY'] for r in costs['rows']]==(['0.00'] if c5 else ['0.75'])*3,'DELTA')
    need(missing['status']=='QUOTE_INCOMPLETE' and
         all(r['totalCNY'] is None and r['deltaCNY'] is None for r in missing['rows']),'NO_PRICE')
    undone=send('undo',version=1)
    need(unpack(undone)==original and all(r['deltaCNY']=='0.00' for r in reprice(undone,True)['rows']),'UNDO')
    client.close()
    out.mkdir(parents=True,exist_ok=False)
    for sub,record,blob in [('original',project,original),('native-input',changed,edited)]:
        path=out/sub/record['file']
        path.parent.mkdir()
        path.write_bytes(blob)
        doc=core.docs(path)
        if sub=='original':
            match=verify_baseline(path,doc)
        part=triple(slot(doc,ref)[0])
        need(part==plan['plan']['old' if sub=='original' else 'new'],'SCHEMATIC_PCB_BOM')
    report=dict(mode='DEEPSEEK_HTTP' if live else 'OFFLINE_HTTP_MOCK',release=False,
                provider=provider,model=request['model'],attempts=[a['code'] for a in request['attempts']],
                parameters=request['parameters'],evidence=request.get('evidence',{}),request=text,command=command,
                original=project['file'],edited=changed['file'],impact=plan['plan'],geometry=geometry(path),
                originalSheet=project['geometry']['schematic'],baselineReference=match,
                baseline=price,editedQuote=costs,missingQuote=missing,
                archiveUndo='MATCH',quoteUndo='MATCH',nativeDRC='NOT_RUN',
                browser='NOT_RUN',optimizationEligible=False)
    (out/'flow.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(provider,'FLOW_MATCH RC',command,'undo MATCH, nativeDRC=NOT_RUN release=false')


def c5_native(out):
    from edit_review import native
    data=json.loads((out/'flow.json').read_bytes())
    need(data['mode']=='OFFLINE_HTTP_MOCK' and not data['release'],'C5_MODE')
    docs=[]
    for folder,key,hashkey in [('original','original','source'),('native-input','edited','target')]:
        name=data[key]
        path=out/folder/name
        need(path.name==name and not path.is_symlink() and path.suffix=='.epro2'
             and path.is_file() and path.stat().st_size<500000 and
             path.resolve().parent==(out/folder).resolve() and
             hashlib.sha256(path.read_bytes()).hexdigest()==data['impact'][hashkey],'C5_ARCHIVE')
        docs.append(core.docs(path))
        if key=='original':
            verify_baseline(path,docs[0])
    verify_edit(docs[0],docs[1],'RC','C1',c5_part(),path.stem)
    need(metric(docs[0],'RC')==metric(docs[1],'RC'),'C5_FREQ')
    folder=out/'native-return'
    missing=[name for name in ('before.epro2','after.epro2','schematic.enet','pcb.enet','drc1.pdf','drc2.pdf')
             if not (folder/name).is_file() or (folder/name).is_symlink()]
    if missing:
        print('BLOCKED C5_MISSING_NATIVE',','.join(missing),'release=false')
        raise SystemExit(2)
    native(path,folder,diagnose_view=True)
    import native_bom
    result=native_bom.audit(folder/'BOM.xlsx',docs[1],path.stem)
    result['bindings']=native_bom.legacy_binding(docs[1])
    print('C5_BOM_MATCH rows=4 unbound=J1,J2 release=false')
    return result


def c51(out):
    """Replay this reviewed return only. DRC figures are tied to the exact PDFs."""
    import native_bom,rc_offers
    manifest=json.loads((ROOT/'brain'/'c51_receipt.json').read_bytes())
    for key,digest in manifest['files'].items():
        p=out/key
        need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(out.resolve())
             and p.stat().st_size<2000000 and hashlib.sha256(p.read_bytes()).hexdigest()==digest,
             'C51_EVIDENCE_CHANGED '+key)
    bom=c5_native(out)
    project=out/'native-input'/manifest['project']
    report=rc_offers.inspect(project)
    need(report['sha256']==rc_offers.C5 and report['unboundRefs']==['J1','J2'],'C51_DESIGN')
    matrix={row['designator']:row for row in bom['rows']}
    for row in report['rows']:
        for ref in row['refs'].split():
            need((matrix[ref]['source_value'],matrix[ref]['source_supplier'])==
                 (row['model'],row['design_supplier_id']),'C51_BOM_LEDGER '+ref)
    files={'normalized_BOM.csv':native_bom.export_csv(bom),
           'C5_offers.csv':rc_offers.template(report),
           'audit.json':json.dumps(dict(bom=bom,review=manifest,pricing=report,
                 nativeRecords='MATCH',release=False),ensure_ascii=False,indent=2).encode('utf8')}
    target=out.parent/'c51'
    target.mkdir(exist_ok=True)
    need(not target.is_symlink() and target.resolve().parent==out.parent.resolve(),'C51_DIR')
    for name,blob in files.items():
        dest=target/name
        need(not dest.is_symlink() and (not dest.exists() or
             (dest.is_file() and dest.stat().st_size==len(blob) and dest.read_bytes()==blob)),
             'C51_OUTPUT_EXISTS '+name)
    for name,blob in files.items():
        if not (target/name).exists():
            with (target/name).open('xb') as f:
                f.write(blob)
    print('C51_REVIEW_MATCH reviewedPDFs=2 DRC=0/0 mapped=2 unbound=J1,J2 quote=INCOMPLETE release=false')


if __name__=='__main__':
    diagnostic = sys.argv[1:]==['native-live-audit']
    out=ROOT/'results'/('flow99-live' if LIVE or diagnostic or sys.argv[1:]==['native-live'] else 'flow99')
    if sys.argv[1:]==['c51']:
        c51(ROOT/'results'/'c5')
    elif sys.argv[1:]==['c5-native']:
        c5_native(ROOT/'results'/'c5')
    elif sys.argv[1:]==['c3a-native']:
        import rc_sheet
        from edit_review import native,contents
        from tempfile import TemporaryDirectory
        out=ROOT/'results'/'c3a'
        path=out/'CP99_C3A_RC.epro2'
        need(path.is_file() and not path.is_symlink() and path.stat().st_size<500000,'C3_INPUT')
        with TemporaryDirectory() as tmp:
            fresh=Path(tmp)/path.name
            core._materialize(dict(id='RC',hz=1060,width=27,height=16),fresh)
            need(contents(fresh)==contents(path),'C3_INPUT_DRIFT')
        rc_sheet.audit(core.docs(path))
        folder=out/'native-return'
        inputs=('before.epro2','after.epro2','schematic.enet','pcb.enet','drc1.pdf','drc2.pdf')
        missing=[n for n in inputs if not (folder/n).is_file() or (folder/n).is_symlink()]
        if missing:
            print('BLOCKED C3A_MISSING_NATIVE',','.join(missing),'release=false')
            raise SystemExit(2)
        native(path,folder,diagnose_view=True)
    elif diagnostic or sys.argv[1:] in (['native'],['native-live']):
        from edit_review import native
        data=json.loads((out/'flow.json').read_bytes())
        need(data['mode']==('DEEPSEEK_HTTP' if out.name=='flow99-live' else 'OFFLINE_HTTP_MOCK'),'MODE')
        path=out/'native-input'/data['edited']
        need(path.resolve().parent==(out/'native-input').resolve() and
             path.suffix=='.epro2' and not path.is_symlink() and
             hashlib.sha256(path.read_bytes()).hexdigest()==data['impact']['target'],'TARGET')
        native(path,out/'native-return',diagnose_view=diagnostic)
    elif LIVE or not sys.argv[1:] or sys.argv[1:]==['c5']:
        c5=sys.argv[1:]==['c5']
        if c5:out=ROOT/'results'/'c5'
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:run(out,server.server_port,LIVE,c5=c5)
            finally:server.shutdown()
    else:raise SystemExit('flow99.py [c51 | c5 | c5-native | c3a-native | native | native-live | native-live-audit | --confirm-deepseek]')