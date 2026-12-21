"""Replay the three unmodified direct imports and compare two independent controls."""
from pathlib import Path
import sys,json
from channel import diagnostic,board_map,docs,physical,pcb_of,PHYSICAL,read,expected,parts,sha,facts

def audit(base,ret,control,native):
    want=expected(read(base/'proof/LDO2/routes.json')['board'])
    cases={}
    for name,f in [('PATH',ret/'PATH'),('SHEET',ret/'SHEET'),('BOTH',ret/'BOTH'),
                   ('S85_A',control),('AI01_NATIVE',native)]:
        r=diagnostic(f)
        direct=name!='AI01_NATIVE'
        for filename in ('before.epro2','after.epro2'):
            x=r[filename]
            assert len(x['links'])==5
            assert all(a['uidMatch'] and a['deviceMatch'] and a['symbolLinked'] and a['footprintLinked']
                       and not a['custom'] for a in x['links'].values())
            assert x['pins']==want and x['channels']==(0 if direct else 5)
            if direct:assert x['geometryKnown']
            x['sha256']=sha(f/filename)
        profile=r['schematic.enet']['profile']
        if name in ('PATH','SHEET','BOTH'):
            assert profile=='PCB_LIKE' and len(r['convertMissing'])==5
        else:assert profile=='SCH_FIELDS_PRESENT'
        en=parts(f/'schematic.enet')
        if profile=='SCH_FIELDS_PRESENT':
            assert len(set(v['Channel ID'] for v in en.values()))==5
            if not direct:
                assert all(en[k]['Channel ID']==v['channel'] for k,v in r['after.epro2']['links'].items())
        r['enetSHA']=sha(f/'schematic.enet')
        cases[name]=r
    print(json.dumps(dict(controls=cases,release=False,decision='DIRECT_BLOCKED',nativeR1='NOT_RUN'),indent=2))

if __name__=='__main__':audit(*map(Path,sys.argv[1:]))
