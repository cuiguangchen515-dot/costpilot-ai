"""Corrupt throwaway copies only. Fail if a known fault escapes a semantic check."""
from pathlib import Path
import tempfile,shutil,sys,json
from verify import cross,read,verify

def main(root):
    verify(root)
    base=next(b for b in read(root/'cases.json') if b['name']=='555')
    cases=[
    ('cam/review-F_Cu.gbr','%TO.P,C1,1*%','%TO.P,C1,99*%','COPPER_PAD'),
    ('cam/review-F_Cu.gbr','%TO.N,N_TRIG*%','%TO.N,GND*%','COPPER_PAD'),
    ('cam/review-F_Cu.gbr','1.410005X','1.310005X','COPPER_PAD'),
    ('cam/review-F_Cu.gbr','D01*','D02*','TRACE_DIFF'),
    ('cam/review-F_Paste.gbr','D03*','D02*','F_Paste'),
    ('cam/review-F_Mask.gbr','D03*','D02*','F_Mask'),
    ('cam/review-Edge_Cuts.gbr','X32000000','X32100000','EDGE'),
    ('cam/review-B_Cu.gbr','G36*','G04*','PLANE'),
    ('cam/review.drl','X1.5Y','X1.7Y','DRILL_COORDS'),
    ('cam/review.drl','T1C0.300','T1C0.400','DRILL_TOOL'),
    ('BOM.csv','C3908399','C15850','PART'),
    ('CPL.csv','18.250000','18.520000','CPL'),
    ('nets.d356','3275V','3279V','IPC_DIFF'),
    ('drc.json','"violations": []','"violations": [1]','DRC'),
    ('reopen.json','"unconnected_items": []','"unconnected_items": [1]','DRC')]
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)/'555';shutil.copytree(root/'555',d)
        cross(d,base)
        for name,a,b,reason in cases:
            p=d/name;raw=p.read_bytes()
            assert a.encode() in raw,(name,a)
            p.write_bytes(raw.replace(a.encode(),b.encode(),1))
            try:cross(d,base)
            except ValueError as e:
                assert str(e).startswith(reason),(name,e)
                print('DETECTED',name,reason)
            else:raise AssertionError('MISSED '+name)
            finally:p.write_bytes(raw)
        cross(d,base)
    print('PASS',len(cases),'mutations; unmodified controls passed')
if __name__=='__main__':main(Path(sys.argv[1]))
