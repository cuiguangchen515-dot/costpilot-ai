"""Replay the pinned R1 evidence and its supplement, without modifying any incoming file.
Pass the original three ZIPs in replay_muse30r1 order, then Muse_return_S30_R1_supplement.zip.
"""
import json,sys,tempfile,zipfile,struct
from pathlib import Path
import replay_muse30r1 as r1
from check_return import check
from reentry22 import normalized
from accept30 import CASES
import bank28 as b

SUPPLEMENT='ea72e367373ea428a51febeceef5aad6935cc9f053865580032a909901b1ac16'
EXPECTED={'duo/pcb.png','duo/after.epro2','duo/pcb.enet','quad/airwires.pdf'}


def close(paths):
    if not __debug__:raise RuntimeError('Use Python without -O')
    assert len(paths)==4
    assert r1.sha(Path(paths[3]).read_bytes())==SUPPLEMENT
    original=r1.replay(paths[:3])
    report={'status':'S28_S30_CLOSED_RC_BANK_SCOPE','release':False,'procurement':False,
            'liveDeepSeek':'NOT_RUN_THIS_BATCH','realQuotes':'INCOMPLETE','hardware':'NOT_TESTED',
            'sourceHashes':dict(zip([Path(p).name for p in paths],r1.HASHES+[SUPPLEMENT])),
            'supersededDuplicatePaths':['duo/'+n for n in original['duplicates']],'cases':{}}
    with (zipfile.ZipFile(paths[0]) as sent,zipfile.ZipFile(paths[1]) as ret,
          zipfile.ZipFile(paths[3]) as sup,tempfile.TemporaryDirectory() as td):
        assert len(sup.infolist())==4 and set(sup.namelist())==EXPECTED and sup.testzip() is None
        root=Path(td)
        for n in sorted(EXPECTED):
            p=root/n
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(sup.read(n))
        issues=check(root)
        assert not issues,issues
        for k,_,_,spec,_ in CASES:
            src=sup if k=='duo' else ret
            base=original['cases'][k]
            title=b.name(spec)
            f=root/(title+'.epro2')
            f.write_bytes(sent.read('cases/'+f.name))
            before=b.c.docs(f)
            after=root/(k+'-after.epro2')
            after.write_bytes(src.read(k+'/after.epro2'))
            doc=b.c.docs(after)
            assert normalized(doc)==normalized(before)
            assert r1.board(before)==r1.board(doc)
            b.native_frame(doc)
            b.check_labels(doc)
            for pcb in [False,True]:assert b.connectivity(doc,spec,pcb)==len(b.pins(spec))
            project=r1.enet(ret.read(base['schematicNetlist']),doc,spec)
            assert project and project==r1.enet(src.read(k+'/pcb.enet'),doc,spec)
            pc=b.c.bridge.pcb_of(doc)
            assert len(b.items(pc,'POUR'))==2
            airfile='quad/airwires.pdf' if k=='quad' else 'duo/pcb-drc.pdf'
            text=r1.pdf(sup if k=='quad' else ret,airfile)
            nets=set(b.pins(spec).values())
            assert '飞线(0)' in text and ('网络('+str(len(nets))+')') in text
            assert all(n+'(' in text for n in nets)
            im=src.read(k+'/pcb.png')
            assert struct.unpack('>II',im[16:24])==(2160,1399 if k=='duo' else 2667)
            report['cases'][k]=dict(title=title,parts=len(b.c.attrs(pc)),pins=len(b.pins(spec)),nets=len(nets),
                airwires=0,airwireEvidence=airfile,schematicWarnings=base['schematicWarnings'],
                schematicErrors=0,pcbDRC={'checks':base['pcbChecks'],'issues':base['pcbIssues'],'roundsR1':1},
                previousPCB=base['previousPCB'],schematicNetlistSource=base['schematicNetlist'],
                netlistPair='MATCH',nativeAfter='MATCH_EXCEPT_ORDER_AND_FILL_CACHE',
                sentSHA256=b.c.bridge.sha(f),afterSHA256=b.c.bridge.sha(after),
                pourBoundaries=len(b.items(pc,'POUR')),cachedFills=len(b.items(pc,'POURED')))
    return report


if __name__=='__main__':print(json.dumps(close(sys.argv[1:]),ensure_ascii=False,indent=2))
