import base64
import copy
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
import core_tools as c
from channels14 import frequency_request
import reentry22
import studio


class Frequency(unittest.TestCase):
    def test_units(self):
        for value in ('10600 Hz','10.6 kHz'):
            error,parts,goal=frequency_request('把 CH0 至 CH3 和 CH7 的截止频率设为 '+value+'，误差不超过 1%')
            self.assertIsNone(error)
            self.assertEqual(set(parts),{0,1,2,3,7})
            self.assertEqual(goal['idealHz'],10610.33)

    def test_missing(self):
        for cmd in ('CH0 截止频率改为10.6','CH3截止频率设为10.6kHz','CH2截止频率设为10.6 MHz ±1%'):
            self.assertEqual(frequency_request(cmd)[0]['status'],'NEEDS_INPUT')

    def test_no_approximation(self):
        for text in ('CH0截止频率改为10600 Hz ±0.01%','CH8截止频率改为10600 Hz ±1%',
                     'CH1截止频率改为0Hz ±1%','CH1截止频率设为10600Hz ±11%',
                     'CH2电容改为10nF，同时CH3截止频率调到10600Hz ±1%'):
            self.assertIsNotNone(frequency_request(text)[0])

    def test_no_repeat(self):
        self.assertEqual(frequency_request('CH0至CH1、CH1 截止频率调至 10.6 kHz ±1%')[0]['status'],'NEEDS_INPUT')


class Reopen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.src=Path(cls.temp.name)/'CPAI1_ADC4_unittest.epro2'
        c._materialize(c.CATALOG['ADC'][0],cls.src,organized=True)

    def send(self,raw):
        return studio.Studio().respond(dict(op='reopen',archive=base64.b64encode(raw).decode()))

    def test_reopen(self):
        r=self.send(self.src.read_bytes())
        self.assertEqual(r['origin']['pins'],73)
        self.assertEqual(r['origin']['cacheRemoved'],0)
        self.assertEqual(r['nativeDRC'],'NOT_RUN')
        self.assertNotEqual(r['origin']['sha256'],r['sha256'])

    def test_reject_files(self):
        for raw in (b'',b'junk',b'0'*(reentry22.LIMIT+1)):
            self.assertEqual(self.send(raw)['reason'],'UNSUPPORTED_IMPORT')
        self.assertEqual(studio.handle_reopen(b'{"op":"generate"}')['status'],'BLOCKED')
        self.assertEqual(studio.handle_reopen(b'{"op":"reopen","archive":"!@"}')['status'],'BLOCKED')
        self.assertEqual(studio.handle_reopen(b'0'*1080001)['reason'],'TOO_LARGE')

    def test_tampered(self):
        original=c.docs(self.src)
        for i in range(4):
            d=copy.deepcopy(original)
            board=c.bridge.pcb_of(d)
            if i==0:c.items(board,'LINE')[0][1]['startX']+=1
            if i==1:c.items(board,'PAD_NET')[0][1]['padNet']='STALE'
            if i==2:c.items(c.page(d),'LINE')[0][1]['endY']+=1
            if i==3:c.items(board,'VIA')[0][1]['centerX']+=1
            with TemporaryDirectory() as tmp:
                p=Path(tmp)/self.src.name
                c.bridge.encode(self.src,d,p)
                self.assertEqual(self.send(p.read_bytes())['reason'],'UNSUPPORTED_IMPORT')

    def test_extra(self):
        blob=io.BytesIO(self.src.read_bytes())
        with ZipFile(blob,'a') as z:z.writestr('notes.txt','unknown')
        self.assertEqual(self.send(blob.getvalue())['reason'],'UNSUPPORTED_IMPORT')
