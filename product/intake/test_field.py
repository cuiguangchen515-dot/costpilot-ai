"""Local adapter checks. No HTTP calls, no native or user evidence generated."""
from pathlib import Path
import json,sys,tempfile,io,zipfile,contextlib
base=Path(__file__).resolve().parent
sys.path[:0]=[str(base),str((base/'CostPilot/brain') if (base/'CostPilot').exists() else base.parents[1]/'brain')]
import muse_collect as collect,field_session as fs,custom_board as cb,intake
if not __debug__:raise SystemExit('assertions required')
def exercise(seed):
    cases=fs.spec_set(seed)
    events=[]
    def run(case,action='build',**kw):
        q=dict(op='custom',spec=cases[case],action=action,**kw)
        r=intake.handle(fs.jsonbytes(q))
        row=fs.event(q,r,cases)
        events.append(dict(row,time='2027-01-01T00:00:00+00:00'))
        return r
    a=run('A')
    assert a['status']=='OK',a.get('reason')
    run('A','verify',verify=a['archive'])
    b=run('B')
    assert b['status']=='OK',b.get('reason')
    run('B','verify',verify=a['archive'])
    run('B','verify',verify=b['archive'])
    run('Open')
    run('Lock')
    assert fs.evaluate(events)['status']=='PENDING_HUMAN',events
    assert fs.evaluate(events[:-1])['status']=='INCOMPLETE'
    assert fs.evaluate([dict(row,archive='a'*64) for row in events])['status']=='BLOCKED'
    assert fs.evaluate(events+[dict(events[-1],outcome='BUILT')])['status']=='BLOCKED'
    assert fs.event(dict(op='custom',action='build',spec={}),a,cases) is None
    print('Synthetic API only',seed,[e['outcome'] for e in events],a['checks']['simulation']['status'])
def fixture(board,folder):
    # In-memory mirrored netlist exercises parsing. This is NOT a cloud export.
    data=fs.nr.load('Cases/'+board+'.result.json')['board']
    original=(base/'Cases'/data['filename']).read_bytes()
    spec=fs.nr.load('Cases/'+board+'.json')
    size,parts,_=cb.parse(spec)
    places,_=cb.place(parts,size)
    d=cb.de
    pc=d.c.bridge.pcb_of(d.c.bridge.docs(io.BytesIO(original)))
    rows={}
    for i,inst in d.items(pc,'COMPONENT'):
        attr=d.c.children(pc,i)
        ref=attr['Designator'];attr['Value']=attr['Nominal']
        attr.update({k:inst['attrs'][k] for k in ('Channel ID','Unique ID')})
        nets=next(a['map'] for a in places if a['ref']==ref)
        rows[ref]=dict(props=attr,pinInfoMap={n:dict(number=n,net=net) for n,net in nets.items()})
    (folder/'reopened.epro2').write_bytes(original)
    (folder/'reopened.enet').write_bytes(d.pack(dict(components=rows)))
    f=folder/'counts.json'
    counts=json.loads(f.read_bytes())
    counts.update(editor='V0.0.0',observedAt='2027-01-01T00:00:00+00:00',erc=[0]*4,first=[126,0],
              second=[126,0],airwires=0,saved=True,bothTabsClosed=True,reopenedSame=True)
    assert collect.counts(dict(counts,second=[125,0]),counts['project'])=='BLOCKED'
    assert collect.counts(dict(counts,airwires=None),counts['project'])=='INCOMPLETE'
    assert collect.counts(dict(counts,saved=False),counts['project'])=='BLOCKED'
    f.write_bytes(fs.jsonbytes(counts))
def paired():
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        fs.prepare(folder)
        for name in ('V33','Nine'):
            assert collect.evidence(folder,name,set(),{})['status']=='INCOMPLETE'
            fixture(name,folder/name)
            result=collect.evidence(folder,name,set(),{})
            assert result['status']=='PENDING_HUMAN' and result['readback']=='MATCH',result
        offline=folder/'Muse_return_Offline.zip'
        manifest=fs.nr.sha((base/'SHA256SUMS.txt').read_bytes())
        with zipfile.ZipFile(offline,'x') as z:
            z.writestr('summary.json',fs.jsonbytes(dict(manifestSHA256=manifest,release=False,softwarePass=False,verifiedSavings=None)))
        path=folder/'out.zip'
        with contextlib.redirect_stdout(io.StringIO()):
            result=collect.collect(folder,path)
        assert result['review']=='INCOMPLETE' and result['interaction']['status']=='NOT_RUN'
        with zipfile.ZipFile(path) as z:
            for k in ('V33','Nine'):
                for suffix in ('reopened.epro2','reopened.enet','counts.json'):
                    assert z.read(k+'/'+suffix)==(folder/k/suffix).read_bytes()
        (folder/'Nine/reopened.enet').write_bytes((folder/'V33/reopened.enet').read_bytes())
        with contextlib.redirect_stdout(io.StringIO()):
            result=collect.collect(folder,folder/'mismatch.zip')
        assert result['native']['Nine']['status']=='BLOCKED' and result['review']=='BLOCKED'
        print('SYNTHETIC PAIR ONLY 2x3 files read back; missing, bad counts, cross-board and missing field trace rejected')
if __name__=='__main__':
    for seed in (0,127,8439,4294967295):exercise(seed)
    if (base/'Cases').is_dir():paired()
    print('browser=NOT_RUN native=NOT_RUN customer=NOT_STARTED release=false')
