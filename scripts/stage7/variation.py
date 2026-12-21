from generate import *
def verify_variations():
    change=[dict(hz=1590),dict(mA=35),dict(hz=2.41),dict(gain=1.147),dict(mA=4.5,vf=2.1),dict(vin=5)]
    stop=[dict(hz=9e8),dict(vin=1.6),dict(hz=0),dict(signal=2.5),dict(vf=3.4),dict(interface='SWD')]
    out=[]
    for q,delta,bad in zip(specs,change,stop):
        alt=generate({**q,**delta,'width':q['width']+2,'height':q['height']+2})
        try:generate({**q,**bad})
        except ValueError as err:print(q['id'],alt['metrics'],'rejected',bad,str(err))
        else:raise ValueError('NEGATIVE_ESCAPED')
        out.append(alt)
    return out
if __name__=='__main__':save(sys.argv[1],verify_variations())
