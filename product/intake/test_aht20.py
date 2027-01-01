"""AHT20 A5 contract checks. Use either the extracted runtime or checkout."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(sys.argv.pop(1)).resolve()/'brain'))
import aht20_model as m
from intake_files import InputError

class Tests(unittest.TestCase):
    def test_reference_injection(self):
        report=m.accuracy_sweep()
        self.assertIs(report['siliconVerified'],False)
        self.assertEqual(len({row['frame'] for row in report['cases']}),9)
        for x,y in [(-.31,0),(.31,0),(0,2.1),(0,-2.1)]:
            with self.assertRaisesRegex(InputError,'REFERENCE_BAND'):m.accuracy_vector(x,y)
    def test_fixed_frame_and_polynomial(self):
        self.assertEqual(m.crc8(b'123456789'),0xf7)
        self.assertEqual(m.decode(bytes.fromhex('18 80 00 06 00 00 23')),(25,50))
        self.assertEqual(m.exercise()['frame'],'18 80 00 06 00 00 23')
    def test_range(self):
        for t in (-40,-10.5,0,25,85):
            for h in (0,0.01,33.25,50,99.99,100):
                m.exercise(t,h)
        for t,h in ((-41,55),(86,0),(0,-1),(0,101),(float('nan'),2)):
            with self.assertRaisesRegex(InputError,'RANGE'):m.Sensor(t,h)
    def test_address_and_time(self):
        d=m.Sensor(0,0)
        for addr,t,why in ((0x71,100,'NACK'),(0x38,99,'TIME')):
            with self.assertRaisesRegex(InputError,why):d.status(addr,t)
        self.assertEqual(d.status(56,100),24)
        with self.assertRaisesRegex(InputError,'INIT_WAIT'):d.write(56,109,m.TRIGGER)
        with self.assertRaisesRegex(InputError,'COMMAND'):d.write(56,110,b'\xac')
        with self.assertRaisesRegex(InputError,'NO_SAMPLE'):d.read(56,110)
        d.write(56,110,m.TRIGGER)
        with self.assertRaisesRegex(InputError,'BUSY'):d.write(56,188,m.TRIGGER)
        with self.assertRaisesRegex(InputError,'BUSY'):d.read(56,189)
        self.assertEqual(d.read(56,190)[0],24)
        with self.assertRaisesRegex(InputError,'TIME'):d.read(56,180)
    def test_uncalibrated_is_not_assumed(self):
        d=m.Sensor(22,30,False)
        self.assertEqual(d.status(56,100),0)
        with self.assertRaisesRegex(InputError,'INIT_REQUIRED'):d.write(56,110,m.TRIGGER)
    def test_corruption(self):
        good=bytes.fromhex('18 80 00 06 00 00 23')
        for i in range(56):
            frame=(int.from_bytes(good,'big')^(1<<i)).to_bytes(7,'big')
            with self.assertRaisesRegex(InputError,'CRC'):m.decode(frame)
        with self.assertRaisesRegex(InputError,'LENGTH'):m.decode(good[:-1])
        for s in (0,0x98):
            frame=bytes([s])+good[1:6]
            with self.assertRaisesRegex(InputError,'STATUS'):m.decode(frame+bytes([m.crc8(frame)]))
    def test_electrical_compatibility(self):
        from custom_board import parse,modules
        spec=modules(['sensor','rx5'])
        _,parts,_=parse(spec)
        parts=[dict(p,map={v['num']:v['net'] for v in p['pins']}) for p in parts]
        pads=[dict(ref='U1',num='2',net='V33',x=5,y=5),dict(ref='C3',num='1',net='V33',x=9,y=5)]
        board=dict(parts=parts,pads=pads)
        self.assertEqual(m.assess(board)['hardware'],'NOMINAL_ONLY')
        pads[1]['x']=13
        self.assertEqual(m.assess(board)['hardware'],'REVIEW')
        pads[1]['x']=9
        next(p for p in parts if p['ref']=='C3')['value']='100n'
        self.assertEqual(m.assess(board)['hardware'],'REVIEW')
        u=next(p for p in parts if p['ref']=='U1')
        u['map'].update({'3':'SDA','4':'SCL'})
        with self.assertRaisesRegex(InputError,'PINMAP'):m.assess(board)
        u['value']='AHT20-F'
        self.assertIsNone(m.assess(board))
    def test_dynamic_lag(self):
        steps=m.transient()
        self.assertEqual(len(steps['humidity']),5)
        self.assertAlmostEqual(steps['humidity'][2]['rh'],55.28482,places=3)
        self.assertLess(steps['thermal'][5]['temperature'],steps['thermal'][1]['temperature'])
        self.assertFalse(steps['siliconVerified'])
        for row in steps['humidity']+steps['thermal']:
            t,h=m.decode(bytes.fromhex(row['frame']))
            self.assertAlmostEqual(t,row['temperature'],places=4)
            self.assertAlmostEqual(h,row['rh'],places=4)
        for seconds,tau in [(-1,5),(1,4),(1,31),(float('nan'),8),(True,5)]:
            with self.assertRaises(InputError):m.dynamic_step(10,20,20,40,seconds,tau)
    def test_outward_only(self):
        part=dict(ref='U1',x=10,y=18,angle=180)
        board=dict(pads=[dict(ref='U1',x=9,y=18,net='GND')],tracks=[],vias=[dict(x=10,y=18.375)])
        with self.assertRaisesRegex(InputError,'UNDER_VIA'):m.keepout(board,part)
        board['vias']=[]
        line=dict(x=8.25,y=18,u=9,v=18,width=.26,net='GND',layer=1)
        board['tracks']=[line]
        self.assertEqual(m.keepout(board,part)['outwardSegments'],1)
        for invalid in [dict(layer=2),dict(net='SCL'),dict(u=10),dict(u=12),dict(y=17,v=19),dict(x=7,u=12,y=19.55,v=19.55)]:
            board['tracks']=[dict(line,**invalid)]
            with self.assertRaisesRegex(InputError,'UNDER_TRACK'):m.keepout(board,part)
        board['tracks']=[dict(line,x=10,y=17,u=10,v=15.75)]
        board['pads'][0].update(x=10,y=17)
        self.assertEqual(m.keepout(board,dict(part,angle=90))['status'],'CLEAR')
    def test_layout_identity(self):
        from custom_board import digest,modules,de
        sensor=modules(['sensor'])
        old=de.sha(de.pack(sensor))
        self.assertNotEqual(digest(sensor),old)
        for spec in [modules(['rc']),dict(sensor,csv=sensor['csv'].replace(',AHT20,AHT20,',',AHT20-F,AHT20,'))]:
            self.assertEqual(digest(spec),de.sha(de.pack(spec)))
if __name__=='__main__':unittest.main()
