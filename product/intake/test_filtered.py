"""Offline check for the fixed filtered AHT20-F reference only. No vendor API."""
import sys,json,math,copy,base64
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import quote_desk as desk
import intake
from intake_files import need
def audit(board):
    items={x['ref']:x for x in board['parts']}
    need(len(items)==len(board['parts'])==7,'器件数变化')
    expected={'U1':('AHT20-F',['','VDD_F','SCL','SDA','GND','']),
              'R3':('360R',['V33','VDD_F']),'C2':('10u',['VDD_F','GND']),
              'R1':('RS-03K4701FT',['VDD_F','SDA']),'R2':('RS-03K4701FT',['VDD_F','SCL']),
              'C1':('100n',['V33','GND']),'J1':('I2C',['V33','GND','SCL','SDA'])}
    for ref,(value,nets) in expected.items():
        a=items.get(ref)
        need(a and a['value']==value and a['map']=={str(i):n for i,n in enumerate(nets,1)},ref+' 的型号、数值或网络变化')
    need(board['unconnected']==0 and len(board['nets'])==5,'网络未连通')
    chip=items['U1']
    need(chip['angle']==180 and chip['x']==10 and chip['y']==12,'传感器位置变化')
    pads=sorted((p for p in board['pads'] if p['ref']=='U1'),key=lambda p:int(p['num']))
    need(len(pads)==6,'焊盘数不符')
    for i,p in enumerate(pads):
        need((p['x'],p['y'],p['w'],p['h'])==((11,9)[i//3],(13,12,11,11,12,13)[i],.8,.5),'U1 焊盘变化')
    for v in board['vias']:
        need(max(abs(v['x']-10),abs(v['y']-12))>1.92,'U1 下方过孔')
    for t in board['tracks']:
        x,y,u,v=t['x']-10,t['y']-12,t['u']-10,t['v']-12
        r=1.5+t['width']/2
        lo,hi=0.,1.
        for start,end in [(x,u),(y,v)]:
            if start==end:
                if abs(start)>r:lo=2.
            else:
                a,c=sorted(((-r-start)/(end-start),(r-start)/(end-start)))
                lo=max(lo,a);hi=min(hi,c)
        if lo<=hi:need(t['layer']==1 and y==v and abs(y) in (0,1) and x*u>0 and min(abs(x),abs(u))>=1,'U1 下方穿线')
    # Simplified DC estimate, both open-drain lines forced low, typical measurement load.
    v=(3.3-360*.00098)/(1+2*360/4700)
    need(v>=2.2,'典型工况估计低于供电下限')
    return dict(typicalBothLowV=round(v,4),nominalTimeConstantMs=3.6,unloaded95pctMs=round(-3.6*math.log(.05),3),native='NOT_RUN',simulation='NOT_RUN',release=False)
def test():
    spec=json.loads((root/'RFQ_RC/input.json').read_bytes())
    def op(s,act='build',**kw):
        return intake.handle(json.dumps(dict(op='custom',action=act,spec=s,**kw)).encode())
    r=op(spec)
    need(r['status']=='OK',r.get('reason','生成失败'))
    b=r['board']
    result=audit(b)
    need(b['digest']==desk.template(root/'RFQ_RC')['digest'],'输入指纹变化')
    need(op(spec,'verify',verify=r['archive'])['status']=='OK','评审包回读失败')
    need(op(spec,'compare',verify=base64.b64encode((root/'RFQ_RC/review.zip').read_bytes()).decode())['status']=='OK','交付内容变化')
    for ref,value in [('R3','3600R'),('R1','470'),('C2','100n')]:
        bad=copy.deepcopy(b)
        next(x for x in bad['parts'] if x['ref']==ref)['value']=value
        try:audit(bad)
        except ValueError:continue
        raise ValueError('漏检 '+ref)
    raw,q=desk.assemble(root/'RFQ_RC')
    need(q['status']=='INCOMPLETE' and q['verifiedSavings'] is None,'空表不应签收')
    old=json.loads((root/'RFQ/input.json').read_bytes())
    need(op(old,'stock',proof=base64.b64encode(raw).decode())['status']=='BLOCKED','错板报价未拒绝')
    print('PASS static checks, 3 mutations, archive and board isolation',result)
if __name__=='__main__':test()
