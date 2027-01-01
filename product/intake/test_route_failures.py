"""Known blocked boards, recovery and no-export contract. No native editor involved."""
import sys,json,base64
from pathlib import Path
from unittest.mock import patch
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(Path(sys.argv[1]).resolve()/'brain')]
import custom_board as cb,intake
from route_proof import check_project
if not __debug__:raise SystemExit('Assertions required')
def call(spec,action='build'):
    return intake.handle(json.dumps(dict(op='custom',action=action,spec=spec)).encode())
def reject(spec,reason,action='build'):
    r=call(spec,action)
    assert r.get('status')=='BLOCKED' and reason in r['reason'], (r.get('status'),r.get('reason'))
    assert not {'board','nativeFile','archive','checked','comparison','native'}.intersection(r)
    return r['reason']
def regression():
    spec=cb.modules(['sensor','led','uart'])
    if (here/'Cases/V33.json').exists():
        assert spec==json.loads((here/'Cases/V33.json').read_bytes())
    real=cb.rt.route
    trace=[]
    def record(pads,order,*args,**kw):
        result,fail=real(pads,order,*args,**kw)
        trace.append((tuple(order),kw.get('anyContact',False),fail))
        return result,fail
    with patch.object(cb.rt,'route',record):
        r=call(spec)
    assert r['status']=='OK',r.get('reason')
    b=r['board']
    assert b['unconnected']==0 and b['minGap']>0 and b['release'] is False
    assert r['checks']['simulation']['status']=='PARTIAL'
    project=check_project('V33',base64.b64decode(r['nativeFile']),b['sha256'])
    assert project['content']=='MATCH'
    assert len({row[:2] for row in trace})==len(trace)
    print('V33',b['sha256'],b['minGap'],'retries',[(mode,net or 'routed') for _,mode,net in trace])
    # Keep the original failures as real routing attempts, not synthetic layouts.
    assert [x[2] for x in trace[:4]]==['GND','SDA','GND','V33']
    assert trace[-1][2]=='' and trace[-1][1]
    for dx,dy in [(2,0),(0,2),(4,4)]:
        r=call(dict(spec,width=54+dx,height=34+dy))
        assert r['status']=='OK',r.get('reason')
        b=r['board']
        assert b['unconnected']==0 and b['minGap']>0 and not b['approvedForFabrication']
        print('V33 resize',b['width'],b['height'],b['minGap'],b['sha256'])
    print('Real input errors',reject(dict(spec,width=43),'J2'),
          reject(dict(spec,csv=spec['csv'].replace('49,17,90','5,17,90')),'间距'),
          reject(dict(spec,csv=spec['csv'].replace('V33 SDA,,,','V33 LOST,,,')),'单端网络'))
    # Exhaustion is an injected fault. Never present it as a native or physical test.
    attempts=[]
    def impossible(pads,order,*a,**kw):
        attempts.append((tuple(order),kw.get('anyContact',False)))
        return None,'GND'
    with patch.object(cb.rt,'route',impossible):
        for action in ('build','verify','compare','native'):
            attempts.clear()
            reason=reject(spec,'GND',action)
            assert 1<=len(attempts)<=7 and len(attempts)==len(set(attempts))
            print('Injected route failure',action,reason)
    with patch.object(cb.rt,'generate',return_value=([],[])):
        print('Injected missing copper',reject(spec,'缺少铜线'))
    print('INTERNAL ONLY | native=NOT_RUN | release=false')
if __name__=='__main__':regression()
