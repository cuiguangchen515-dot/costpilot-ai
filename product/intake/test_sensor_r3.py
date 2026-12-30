"""R3 candidate only. No vendor API or native DRC."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import quote_desk as desk
import intake
def go():
    spec=json.loads((desk.HERE/'RFQ/input.json').read_bytes())
    def op(s,act='build',**args):
        return intake.handle(json.dumps(dict(op='custom',spec=s,action=act,**args)).encode())
    original=dict(spec,csv=spec['csv'].replace('AHT20-F','AHT20'))
    prev=op(original)
    assert prev['board']['digest'].startswith('68e2b1b5889e')
    new=op(spec)
    board=new['board']
    assert board['digest']==desk.template(desk.HERE/'RFQ')['digest']
    assert new['status']=='OK' and board['unconnected']==0 and not board['release']
    assert op(spec,'verify',verify=new['archive'])['checked']['files']==17
    assert op(spec,'compare',verify=prev['archive'])['status']=='BLOCKED'
    raw,q=desk.assemble(desk.HERE/'RFQ')
    assert q['status']=='INCOMPLETE' and q['verifiedSavings'] is None
    assert op(original,'stock',proof=desk.base64.b64encode(raw).decode())['status']=='BLOCKED'
    assert op(dict(spec,csv=spec['csv'].replace('SCL:SCL','SDA:SCL')))['status']=='BLOCKED'
    for angle in [0,90,180,270]:
        s=dict(spec,csv=spec['csv'].replace('GND:GND NC,,,','GND:GND NC,10,12,'+str(angle)))
        b=op(s)['board']
        assert not b['unconnected']
        for v in b['vias']:
            assert max(abs(v['x']-10),abs(v['y']-12))>1.92
        for t in b['tracks']:
            # Intersect the line with the square expanded by its copper radius.
            # Only outward top-layer connections at the four used pads may cross.
            x,y,u,v=t['x']-10,t['y']-12,t['u']-10,t['v']-12
            if angle%180:x,y,u,v=y,x,v,u
            r=1.5+t['width']/2
            lo,hi=0.,1.
            for start,end in [(x,u),(y,v)]:
                if start==end:
                    if abs(start)>r:lo=2.
                else:
                    a,c=sorted(((-r-start)/(end-start),(r-start)/(end-start)))
                    lo=max(lo,a);hi=min(hi,c)
            if lo<=hi:
                assert t['layer']==1 and y==v and abs(y) in (0,1) and x*u>0 and min(abs(x),abs(u))>=1,t
    print('PASS candidate, four rotations, no underside crossings, wrong pin and mismatched board rejected | native DRC NOT_RUN')
if __name__=='__main__':
    if not __debug__:raise SystemExit('no -O')
    go()
