import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from desktop_probe import probe
from policy import deletion_review,quality

class Policy(unittest.TestCase):
    def test_protection(self):
        for role in ('overcurrent','reverse','isolation','required','unknown','optional'):
            d=deletion_review('F1',{'F1':dict(reviewed=True,basis='test',roles=[role])})
            self.assertFalse(d['canWrite'])
            self.assertEqual(d['status'],'REVIEW' if role=='optional' else 'BLOCKED')
            self.assertTrue(d['reason'])
        self.assertEqual(deletion_review('D1',{})['status'],'BLOCKED')
    def test_drc_alone_not_enough(self):
        gates=dict(drc='PASS',nets='PASS',safety='PASS',proof='PASS')
        m=dict(missingLabels=0,blockedLabels=0,bboxConflicts=0,readability=1,alignment=1,
               lengthMm=10,viaCount=2,baselineLengthMm=10,baselineViaCount=2,baselineComparable=True)
        self.assertEqual(quality(m,**gates)['status'],'REVIEW')
        gates['calibrated']=True
        self.assertEqual(quality(m,**gates)['status'],'PASS')
        for key,value,expected in [('bboxConflicts',1,'BLOCKED'),('blockedLabels',1,'BLOCKED'),
                                      ('missingLabels',None,'REVIEW'),('alignment',0,'BLOCKED'),
                                      ('baselineComparable',False,'REVIEW'),('lengthMm',float('nan'),'REVIEW')]:
            self.assertEqual(quality({**m,key:value},**gates)['status'],expected)
        for k in ['nets','drc','safety','proof']:
            self.assertEqual(quality(m,**{**gates,k:'FAIL'})['status'],'BLOCKED')
    def test_cli_simulated(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'lceda-pro'
            exe.touch()
            def fake(argv,**kw):
                self.assertIn(argv[1],['--help','doctor','doc'])
                stdout=(b'{"ok":true,"value":{"connected":true,"versionMatch":true}}' if argv[1]=='doctor'
                        else b'{"ok":true,"value":{"callPath":"dmt_Project","methods":[{"name":"getCurrentProjectInfo"}]}}')
                return SimpleNamespace(returncode=0,stdout=stdout)
            v=probe(exe,fake)
            self.assertEqual((v['status'],v['projectRead']),('CLI_CONNECTED_ONLY','NOT_RUN'))
            self.assertEqual(probe(exe,lambda *a,**k:SimpleNamespace(returncode=0,stdout=b'{}'))['status'],'BLOCKED')
if __name__=='__main__':unittest.main()
