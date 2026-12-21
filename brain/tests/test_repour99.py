import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import r4
import copy99
from test_bus6r2 import doc


class Repour(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.exe=Path(tmp.name)/'lceda-pro.exe'
        self.exe.touch()
        self.sample=r4.project(r4.reference('BUS6'))
        self.source=doc([v[:3]+[20.4724,33.8583] for v in self.sample['vias']],r4.UID)
        for v in self.sample['vias']:
            v[3:]=[20.4,33.8]
        self.mode=''
        self.reads=self.writes=0

    def request(self,exe,args):
        if args[0]=='doctor':
            return dict(connected=True,versionMatch=True)
        if args[0]=='session':
            return [dict(title=r4.NAME,sessionId='session',status='alive',headless=False)]
        rebuild=Path(args[args.index('--code-file')+1]).name=='repour99.js'
        opts=json.loads(args[args.index('--args')+1])
        mode='pass'
        if rebuild:
            if self.mode=='badPour': mode='badPour'
            if self.mode=='switch': opts['key']='another'
        else:
            self.reads+=1
            if (self.reads==1 and self.mode!='clean') or self.mode=='dirty' or (self.mode=='later' and self.reads==3):
                mode='dirty'
        uid=r4.UID if self.mode!='old' else 'old'
        name=r4.NAME if self.mode!='original' else 'CP98_BUS6'
        payload=dict(r4=dict(uid=uid,name=name,rebuild=rebuild),sample=self.sample,source=self.source,
                     mode=mode,r2args=opts)
        raw=subprocess.run(['node',str(Path(__file__).with_name('native99_mock.cjs'))],
            input=json.dumps(payload).encode(),capture_output=True,check=True,timeout=12)
        value=json.loads(raw.stdout)
        if rebuild: self.writes+=value['checks']
        out=value['result']
        if self.mode=='drift' and self.reads==2:
            out['after']['tracks'][0][-1]+=0.01
        if self.mode=='noFills' and self.reads>=2:
            for k in ('copper','copperAfter'):
                out[k][0][2]=0
        return out

    def run_case(self,mode=''):
        self.mode=mode
        self.reads=self.writes=0
        report=r4.run(self.exe,self.request)
        self.assertFalse(report['release'])
        self.assertNotIn('do-not-copy',json.dumps(report))
        self.assertNotIn(r4.UID,json.dumps(report))
        return report

    def test_copy(self):
        p=copy99.make(self.exe.parent)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),r4.COPY)
        self.assertEqual(copy99.uid('PCB'),r4.UID)

    def test_recovery(self):
        report=self.run_case()
        self.assertEqual(report['status'],'REPOUR_DRC_RECOVERED',report)
        self.assertEqual(self.writes,1)
        self.assertEqual(self.reads,3)
        self.assertEqual(report['strict'],'DIFF')
        self.assertEqual(report['before']['hintGroups']['connectivity'],1)

    def test_protect_original(self):
        for mode in ['old','original','switch','badPour']:
            r=self.run_case(mode)
            self.assertEqual(r['status'],'BLOCKED')
            self.assertEqual(self.writes,0)

    def test_clean(self):
        self.assertEqual(self.run_case('clean')['status'],'ALREADY_CLEAN')
        self.assertEqual(self.writes,0)

    def test_no_fills(self):
        self.assertEqual(self.run_case('noFills')['reason'],'FILLS_UNCONFIRMED')

    def test_dirty(self):
        self.assertEqual(self.run_case('dirty')['reason'],'POST_DRC_NOT_CLEAN')

    def test_later(self):
        self.assertEqual(self.run_case('later')['reason'],'POST_DRC_NOT_CLEAN')

    def test_drift(self):
        self.assertEqual(self.run_case('drift')['reason'],'LIVE_DIFF')

    def test_before_change(self):
        self.sample['pads'][0][2]='GND'
        self.assertEqual(self.run_case()['status'],'BLOCKED')
        self.assertEqual(self.writes,0)
