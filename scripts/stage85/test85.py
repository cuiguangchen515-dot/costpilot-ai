"""Regression tests using throwaway copies. Never republish constructed data as web observations."""
from gate import *
from web84 import rail_map,check_symbols
from audit84 import checkcase
from audit85 import audit
import tempfile,shutil,contextlib,io
def controls(old,ret,new):
    count=0
    def reject(name,f):
        nonlocal count
        try:f()
        except (KeyError,ValueError):count+=1;print('rejected',name);return
        raise AssertionError('FALSE_PASS '+name)
    f=ret/'LDO2';p=f/'after.epro2';e=f/'schematic.enet'
    folder=old/'proof/LDO2';b=read(folder/'routes.json')['board']
    rails=rail_map(folder,expected(b));r='#PWR001';name,x,y=rails[r]
    check(len(check_symbols(p,e,rails=rails))==5 and len(rails)==12,'RAIL_POSITIVE')
    reject('undeclared power symbols',lambda:check_symbols(p,e))
    for label,k in [('rail net',('GND',x,y)),('rail x',(name,x+.1,y)),('rail y',(name,x,y-.1))]:
        reject(label,lambda:check_symbols(p,e,rails={**rails,r:k}))
    reject('missing rail',lambda:check_symbols(p,e,rails={**rails,'#PWR013':rails[r]}))
    reject('ordinary device treated as rail',lambda:check_symbols(p,e,rails={**rails,'J1':rails[r]}))
    reject('foreign BOM',lambda:bom(ret/'NODE4/bom.xlsx',b,parts(e)))
    for case in ('LDO_A','LDO_B','NODE4','NODE6'):
        res=evaluate(new,case,ret/('LDO2' if case.startswith('LDO') else case))
        check('REUSED_PROJECT' in res['issues'] and any('TITLE' in v for v in res['issues']),'STALE_INPUT')
        count+=1;print('rejected reused case',case)
    with tempfile.TemporaryDirectory() as td:
        path=Path(td);d=path/'kit'
        shutil.copytree(new,d)
        def probe(file,action,fn):
            raw=file.read_bytes();alt=action(raw)
            check(alt!=raw,'TEST_NOOP')
            file.write_bytes(alt)
            try:reject(file.name,fn)
            finally:file.write_bytes(raw)
        def silent():
            with contextlib.redirect_stdout(io.StringIO()):audit(d)
        silent()
        probe(d/'guard'/GUARD,lambda raw:raw+b'_',silent)
        probe(d/'matrix.json',lambda raw:raw.replace(b'$1ie14',b'$1ie99'),silent)
        for case in ('NODE4','NODE6'):
            loc=d/'proof'/case
            def verify():checkcase(loc,ports=True)
            probe(loc/'nets.xml',lambda raw:raw.replace(b'name="GND" class=',b'name="/GND" class=',1),verify)
            probe(loc/'review.kicad_sch',lambda raw:raw.replace(b'(shape bidirectional)',b'(shape passive)',1),verify)
            probe(loc/'cam/review-In1_Cu.gbr',lambda raw:raw.replace(b'%TO.N,GND*%',b'%TO.N,WRONG*%'),verify)
        probe(d/'projects/CP85_LDO_B.zip',lambda raw:raw+b'x',silent)
    print(count,'negative controls rejected, release=false')
if __name__=='__main__':controls(*map(Path,sys.argv[1:]))
