"""No downloads. A fast headless check of this checkout, never a release gate."""
from pathlib import Path
import base64,hashlib,io,json,sys,zipfile
if not __debug__ or sys.version_info<(3,11):raise SystemExit('Use Python 3.11+ without -O')
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home.parents[1]/'brain')]
import offline_job
sys.addaudithook(offline_job.guard)
import intake,custom_board as cb,quote_desk
def check(spec,action,**fields):
    data=json.dumps(dict(op='custom',action=action,spec=spec,**fields)).encode()
    result=intake.handle(data)
    assert result['release'] is False
    return result
def main():
    import ast
    for name,key in [('build.py','VERSION'),('install.py','VERSION'),('make_wheel.py','RUNTIME')]:
        tree=ast.parse((home/name).read_text('utf8'))
        pins=[ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
              and any(isinstance(x,ast.Name) and x.id==key for x in n.targets)]
        assert pins==[cb.de.VERSION], name+' review version mismatch'
    spec=dict(width=44,height=26,qty=100,csv=cb.HEADER+"""
J1,INPUT,HDR2,IN GND,4,13,90
R1,1k,0603,IN OUT,,,
C1,100n,0603,OUT GND,,,
J2,OUTPUT,HDR2,OUT GND,40,13,90""")
    r=check(spec,'build')
    assert r['status']=='OK',r.get('reason')
    assert r['board']['unconnected']==0 and not r['board']['approvedForFabrication']
    raw=base64.b64decode(r['archive'],validate=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        for row in z.read('SHA256SUMS').decode().splitlines():
            h,n=row.split('  ',1)
            assert hashlib.sha256(z.read(n)).hexdigest()==h
        q=json.loads(z.read('Tables/quotes.json'))
        assert q==check(spec,'stock')['form']
        assert z.read('Project/'+r['board']['filename'])==base64.b64decode(r['nativeFile'])
    assert check(spec,'verify',verify=r['archive'])['status']=='OK'
    revision=dict(spec,csv=spec['csv'].replace('R1,1k','R1,2k'))
    r2=check(revision,'build')
    assert r2['status']=='OK' and r2['board']['digest']!=r['board']['digest']
    for failure in [check(revision,'verify',verify=r['archive']),
                    check(dict(spec,width=31),'build')]:
        assert failure['status']=='BLOCKED' and not {'archive','nativeFile','board'}&failure.keys()
    # No private data and no supplier call. Require the public blank BOM to stay incomplete.
    _,review=quote_desk.assemble(home/'closeout/RFQ_RC')
    assert review['status']=='INCOMPLETE' and len(review['missing'])==47 and review['verifiedSavings'] is None
    print(json.dumps(dict(scope='OFFLINE_CORE',checks='MATCH',version=cb.de.VERSION,
            generatedAndReadBack=True,revisionChanged=True,staleAndInvalidRejected=True,
            simulation=r['checks']['simulation']['status'],quote='INCOMPLETE',open=47,
            verifiedSavings=None,frontend='NOT_RUN',native='NOT_RUN',customer='NOT_STARTED',release=False)))
if __name__=='__main__':main()
