import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from bus6r2 import diagnose, project, reference


def doc(vias,uid='pcb'):
    header='{"type":"DOCHEAD"}||'+json.dumps(dict(docType='PCB',uuid=uid))+'|'
    return '\n'.join([header]+[json.dumps(dict(type='VIA',id=str(i)))+'||'+json.dumps(
        dict(zip(('netName','centerX','centerY','holeDiameter','viaDiameter'),v)))+'|'
        for i,v in enumerate(vias)])


class CrossCheck(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.exe=Path(tmp.name)/'lceda-pro.exe'
        self.exe.touch()
        self.sample=project(reference('BUS6'))
        self.source=doc(self.sample['vias'])
        self.mode='pass'
        self.calls=0

    def call(self,exe,args):
        if args[0]=='doctor':
            return dict(connected=True,versionMatch=True)
        if args[0]=='session':
            return [dict(sessionId='demo',headless=False,status='alive',title='CP98_BUS6')]
        opts=json.loads(args[args.index('--args')+1])
        self.calls+=1
        if self.mode=='switch' and self.calls>1:
            opts['key']='different'
        payload=dict(sample=self.sample,mode=self.mode,source=self.source,r2args=opts)
        output=subprocess.run(['node',str(Path(__file__).with_name('native99_mock.cjs'))],
            capture_output=True,input=json.dumps(payload).encode(),check=True,timeout=12)
        result=json.loads(output.stdout)['result']
        if self.mode=='unstable' and self.calls==2:
            result['sourceAfter']['vias'][0][3]=18
        return result

    def go(self):
        r=diagnose(self.exe,self.call)
        self.assertFalse(r['release'])
        for word in ['VCC','GND','tab','private','DOCHEAD','demo']:
            self.assertNotIn('"'+word+'"',json.dumps(r))
        return r

    def measured(self):
        for v in self.sample['vias']:
            v[3:]=[20.4,33.8]

    def test_exact(self):
        self.assertEqual(self.go()['status'],'BUS6_FIELDS_AND_DRC_MATCH')

    def test_api_only(self):
        self.measured()
        r=self.go()
        self.assertEqual(r['nativeDRC'],'PASS',r)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertEqual(r['reason'],'STRICT_VIA_DIFF')
        self.assertEqual(r['source']['referenceOverlap'],38)
        self.assertEqual(r['source']['apiOverlap'],0)

    def test_source_also_changed(self):
        self.measured()
        self.source=doc(self.sample['vias'])
        r=self.go()
        self.assertEqual(r['source']['apiOverlap'],38)
        self.assertEqual(r['source']['referenceOverlap'],0)
        self.assertEqual(r['strict'],'DIFF')
        self.assertEqual(r['nativeDRC'],'PASS')

    def test_one_new_difference(self):
        self.measured()
        self.sample['vias'][0][3]+=0.01
        self.assertEqual(self.go()['reason'],'NEW_LIVE_DIFF')
        self.assertEqual(self.calls,1)

    def test_unknown_source(self):
        self.source=None
        r=self.go()
        self.assertEqual(r['reason'],'SOURCE_UNCONFIRMED')
        self.assertEqual(r['nativeDRC'],'PASS')

    def test_drc(self):
        for mode,out in [('groups','CONFLICT'),('fail','FAIL'),('throw','UNCONFIRMED'),('shape','UNCONFIRMED')]:
            self.mode=mode
            r=self.go()
            self.assertEqual(r['nativeDRC'],out)
            self.assertEqual(r['status'],'BLOCKED')

    def test_different_tab(self):
        self.mode='switch'
        self.assertEqual(self.go()['reason'],'WRONG_DOCUMENT')

    def test_changed_source(self):
        self.mode='unstable'
        self.assertEqual(self.go()['reason'],'SOURCE_CHANGED')

    def test_unbound(self):
        self.source=doc(self.sample['vias'],'other')
        self.assertEqual(self.go()['reason'],'SOURCE_UNCONFIRMED')

    def test_unexpected_source(self):
        self.source=doc(self.sample['vias'][:-1])
        self.assertEqual(self.go()['reason'],'NEW_SOURCE_DIFF')
        self.assertEqual(self.calls,1)
