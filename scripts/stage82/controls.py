"""Run using S8.1 build and unmodified historical S7.3 and S7.2 return folders.
Only the standard profile can be tested against actual S7.3 geometry.
"""
from bridge import reference,inspect,candidate,Path,sys,contract,check,json,sha,pcb_of,docs,parts,delta
from tempfile import TemporaryDirectory

def rejected(call):
    try:call()
    except (ValueError,FileExistsError,KeyError):return
    raise AssertionError('accepted negative control')

def main(build,positive,raw):
    for n in contract:
        src=positive/n;p=src/'after.epro2';e=src/'after.enet';base=build/'standard'/n
        for t in ['direct','standard','guard']:
            want,dnp=reference(build/t/n,n,t)
            if t=='guard':
                check(want['TVS1.1']==want['J1.1'] and want['TVS1.2']=='GND','TVS')
            if t!='standard':
                def wrong():
                    r=inspect(build/t/n,n,t,p,e)
                    if r['decision']=='BLOCKED':raise ValueError('ok')
                rejected(wrong)
        r=inspect(base,n,'standard',p,e)
        check(r['fileCheck']=='MATCH' and r['nativeDRC']=='UNKNOWN' and not r['release'],'OLD_STANDARD')
        with TemporaryDirectory() as td:
            out=Path(td);net=out/'wrong.enet'
            for fault in ('pin','bom','missing','convert','uid','symbol','supplier'):
                v=json.loads(e.read_bytes());c=next(iter(v['components'].values()))
                if fault=='pin':next(iter(c['pinInfoMap'].values()))['net']='BAD'
                elif fault=='missing':c['props'].pop('Add into BOM')
                else:
                    k={'bom':'Add into BOM','convert':'Convert to PCB','uid':'Unique ID','symbol':'Symbol','supplier':'Supplier'}[fault]
                    c['props'][k]='no' if fault in ('bom','convert') else 'BAD'
                net.write_text(json.dumps(v))
                def bad():
                    a=inspect(base,n,'standard',p,net)
                    if a['decision']=='BLOCKED':candidate(base,n,'standard',p,net,out,a)
                rejected(bad)
                check(not list(out.glob('*.epro2')),'UNSAFE_COPY')
        print(n,'reference x3; old standard geometry matches; 2 wrong profiles and 7 corrupt inputs blocked')
    with TemporaryDirectory() as td:
        out=Path(td);base=build/'standard'/'RC';src=raw/'RC'
        p=src/'after.epro2';e=src/'after.enet';source=sha(p)
        r=inspect(base,'RC','standard',p,e)
        check(set(r['issues'])=={'FIELD_DIFF','ATTRIBUTE_DIFF'},'EXPECTED_HISTORICAL_ERROR')
        z=candidate(base,'RC','standard',p,e,out,r)
        saved=out/z['file']
        rejected(lambda:candidate(base,'RC','standard',p,e,out,r))
        check(sha(p)==source and sha(saved)==z['sha256'] and not delta(pcb_of(docs(saved)),parts(e)),'OVERWRITE')
        print('Historical RC: new isolated copy, no attribute deltas; overwrite rejected')
        # Synthetic setup for DNP branch only. No claim about a direct board in the editor.
        d=json.loads((base/'routes.json').read_bytes());d['board']['policy']='direct'
        for c in d['board']['parts']:c['dnp']=c['ref'].startswith('J')
        (out/'routes.json').write_text(json.dumps(d))
        for f in ['Fitted_BOM.csv','Fitted_CPL.csv']:(out/f).write_bytes((build/'direct'/'RC'/f).read_bytes())
        a=inspect(out,'RC','direct',p,e)
        check({'BOM_FLAG_J1','BOM_FLAG_J2'}<=set(a['issues']),'DNP_SIGNAL')
        x=candidate(out,'RC','direct',p,e,out,a)
        check(x['excludeFromBOM']==['J1','J2'] and x['requiresRepour'],'DNP_COPY')
        print('Synthetic DNP policy: detected both incorrect flags, candidate read back. Native behavior NOT_RUN.')
    print('18 reference contracts, 6 historical controls, 54/54 mismatch cases blocked; NO S8 web acceptance.')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
