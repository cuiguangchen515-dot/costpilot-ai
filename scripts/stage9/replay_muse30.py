"""Recheck Muse S28-30 evidence without running any returned code. Requires PyMuPDF for PDF text."""
import hashlib,io,json,sys,zipfile,re,tempfile
from pathlib import Path
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'brain'))
import bank28 as b
from accept30 import CASES,api
import flow30 as flow

def sha(x):return hashlib.sha256(x).hexdigest()
from reentry22 import normalized

def replay(path):
    assert sha(path.read_bytes())=='f30181a7c977867493693ac22eed21e8ba877ff6c08e3fc69bfaef3a655032e3'
    with zipfile.ZipFile(path) as z,tempfile.TemporaryDirectory() as td:
        assert len(set(z.namelist()))==len(z.namelist())==74 and z.testzip() is None
        for name,n in [('checks',13),('checks_fix',10)]:
            d=json.loads(z.read('workbench/'+name+'.json'))
            assert len(d)==n and all(v is True for v in d.values())
        for k,start,edit,spec,delta in CASES:
            old=flow.interpret(start,None)
            assert flow.interpret(edit,old)==spec
            root='native/'+k+'/'
            folder='workbench/'+k+'/downloads/'
            quote=json.loads(z.read(folder+'RC30_DEMO.json'))
            amounts=api(spec=spec,before=old,count=100)
            assert quote['cost']==amounts and amounts['delta']==delta and quote['release'] is False
            for rev,lanes in [('before',old),('current',spec)]:
                title='CP30_'+'_'.join(str(a)+str(v) for a,v in lanes)
                archive=z.read(folder+title+'.epro2')
                assert sha(archive)==quote[rev]
                decoded=b.recover(b.base64.b64encode(archive))
                assert decoded['spec']==lanes
            base=Path(td)/'source.epro2'
            base.write_bytes(archive)
            expected=normalized(b.c.docs(base))
            want=b.pins(spec)
            for typ in ['pcb','schematic']:
                comps=json.loads(z.read(root+typ+'.enet'))['components']
                got={c['props']['Designator']+'.'+i:p['net'] for c in comps.values()
                     for i,p in c['pinInfoMap'].items()}
                assert got==want and len(comps)*2==len(want)
            for ver in ['before','after']:
                p=Path(td)/(ver+'.epro2')
                p.write_bytes(z.read(root+ver+'.epro2'))
                d=b.c.docs(p)
                assert normalized(d)==expected
                pc=b.c.bridge.pcb_of(d)
                assert b.c.pin_map(pc)==want
                assert b.connectivity(d,spec,False)==b.connectivity(d,spec,True)==len(want)
                assert len(b.items(pc,'POURED'))==(2 if ver=='after' else 0)
            times=[]
            for nm in ['open','drc1','closed','reopened','drc2']:
                with pymupdf.open(stream=z.read(root+nm+'.pdf'),filetype='pdf') as doc:
                    s=' '.join(' '.join(pg.get_text().split()) for pg in doc)
                if nm.startswith('drc'):
                    assert 'DRC检查完成，未发现问题' in s and '126项' in s and '全部 (0)' in s
                    times.append(re.search(r'检查时间 (\d+-\d+-\d+ \d+:\d+:\d+)',s)[1])
                else:
                    assert title in s and (('工程基础属性' in s.replace(' ',''))==(nm=='closed'))
            assert times[0]<times[1]
            print(k,'pins',len(want),'two PCB DRC reports 126/0',times,'demo delta',delta/10000)
    print('MATCH original evidence | SCH warnings per Muse 22 / 43 | airwires UNKNOWN | release=false')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use Python without -O')
    replay(Path(sys.argv[1]))
