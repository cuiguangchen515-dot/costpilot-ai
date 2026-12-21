from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json,unittest,zipfile
import start
from desktop_cases import synthetic

class Wizard(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.exe=self.root/'lceda-pro'
        self.exe.touch()
        self.rc=start.ROOT.parents[1]/'brain/templates/CP73_RC_NATIVE.epro2'
        self.idx=synthetic(self.rc,self.root).rename(self.root/'CP98_RC.eprj3')
        self.session=dict(sessionId='private-id',status='alive',path=str(self.idx),title='CP98_RC | app')
        self.live=start.f.scan(self.idx)
        self.entries=[self.session]
    def fake(self,argv,**kw):
        r=dict(doctor=dict(connected=True,versionMatch=True),doc=dict(callPath='dmt_Project',
            methods=[dict(name='getCurrentProjectInfo')]),session=self.entries,
            invoke=dict(state='READ',tracks=13,vias=4,refs=list(self.live['signature']['parts']),
                        nets=list(self.live['signature']['nets'])))[argv[1]]
        return SimpleNamespace(returncode=0,stdout=json.dumps(dict(ok=True,value=r)).encode())
    def test_match(self):
        with patch.object(start,'ROOT',self.root):
            result=start.test_active(str(self.exe),self.rc,self.fake)
            self.assertEqual(result['status'],'LIVE_PCB_SUMMARY_MATCH')
            dest=start.archive(result)
            with zipfile.ZipFile(dest) as z:
                self.assertEqual(len(z.namelist()),2)
                raw=z.read('report.json')
                for term in [self.session['sessionId'],self.live['uid'],str(self.root),'CP98_RC.eprj3']:
                    self.assertNotIn(term.encode(),raw)
    def test_no_file(self):
        self.session['path']=None
        r=start.test_active(str(self.exe),self.rc,self.fake)
        self.assertEqual(r['status'],'CLI_SUMMARY_ONLY')
        self.assertEqual(r['folder'],'NOT_RUN')
    def test_many(self):
        self.entries*=2
        with self.assertRaisesRegex(start.f.Stop,'SESSION_NOT_UNIQUE'):
            start.test_active(str(self.exe),self.rc,self.fake)
    def test_wrong_file(self):
        self.session['path']='unrelated.eprj3'
        self.assertIsNone(start.test_active(str(self.exe),self.rc,self.fake))
if __name__=='__main__':unittest.main()
