import unittest
from clean89 import *


class Regression(unittest.TestCase):
    def test_intervals(self):
        def line(x,y,layer=0,net='SDA',w=.2):
            return dict(layer=layer,net=net,width=w,points=[(x,2),(y,2)])
        for t in (line(2,4,layer=1),line(2,4,net='SCL'),line(2,4,w=.25),line(4,6)):
            self.assertFalse(dedup([line(1,4),t])[1])
        rows=[line(1,4),line(5,2),line(3,2)]
        clean,changes,_,_=dedup(rows)
        self.assertEqual(sum(x['excessMm'] for x in changes),3)
        self.assertEqual(len(clean),4)
        self.assertFalse(dedup(clean)[1])
        self.assertEqual(coverage(clean),coverage(rows))

    def test_full_profiles(self):
        for n,count in zip(NAMES,[0,1,1,0,0,2,1]):
            b,f,_,_,d=model(n)
            raw=f['CP84_'+n+'.kicad_pcb']
            clean,changes=revised(raw,d)
            self.assertEqual(len(changes),count)
            self.assertEqual(fixed(parse(raw)),fixed(parse(clean)))
            self.assertEqual(coverage(extract(parse(raw),d)),coverage(extract(parse(clean),d)))
            self.assertFalse(revised(clean,d)[1])

    def test_invalid_inputs(self):
        b,f,_,_,d=model('BUS4')
        raw=f['CP84_BUS4.kicad_pcb']
        src=parse(raw)
        seg=next(x for x in src if x[0]=='segment')
        changes=[('width','0.01','TRACK_WIDTH'),('layer','"In2.Cu"','ROUTE_LAYER'),
                 ('net','"SDA"','NET_NAME'),('start','-5','COORDINATES'),
                 ('end','700','OFF_BOARD'),('uuid','"xx"','TRACK_ID')]
        for field,value,reason in changes:
            attr=next(x for x in seg if x[0]==field)
            old=attr[1]
            attr[1]=value
            with self.assertRaisesRegex(ValueError,reason):
                extract(src,d)
            attr[1]=old
        with self.assertRaisesRegex(ValueError,'DUPLICATE_FIELD'):
            extract(src[:-1]+[seg+[seg[1]]],d)
        with self.assertRaisesRegex(ValueError,'TRACK_ID'):
            extract(src+[seg],d)
        with self.assertRaises(ValueError):
            parse(raw+b'()')
        with TemporaryDirectory() as tmp:
            out=Path(tmp)/'untouched'
            with self.assertRaisesRegex(ValueError,'NON_TRACK_CHANGE'):
                convert('BUS4',raw.replace(b'(thickness 1.6)',b'(thickness 1.8)'),out)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError,'OUTPUT_EXISTS'):
                convert('BUS4',raw,Path(tmp))

    def test_real_route_change(self):
        n='BUS4'
        b,f,_,_,d=model(n)
        raw=f['CP84_BUS4.kicad_pcb']
        src=parse(raw)
        segment=next(x for x in src if x[0]=='segment')
        width=next(p for p in segment if p[0]=='width')
        self.assertEqual(width[1],'0.2')
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/'example'
            width[1]='0.21'
            report=convert(n,serialize(src).encode(),dest)
            self.assertEqual([x[2] for x in report['added']],[.21])
            self.assertEqual([x[2] for x in report['removed']],[.2])
            self.assertFalse(report['release'])
            self.assertEqual(report['nativeDRC'],'NOT_RUN')
            # Real missing trace should be refused by KiCad, no output should be published.
            src.remove(segment)
            dest=Path(tmp)/'negative'
            with self.assertRaisesRegex(ValueError,'KICAD_PCB_DRC'):
                convert(n,serialize(src).encode(),dest)
            self.assertFalse(dest.exists())


if __name__=='__main__':
    unittest.main(verbosity=2)
