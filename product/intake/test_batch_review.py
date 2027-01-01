"""No external processes. Exercise the real entry point with simulated job exits."""
import contextlib,hashlib,io,json,os,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import batch_review as batch
import offline_job

class BatchTests(unittest.TestCase):
    def _exercise(self,fault=''):
        with tempfile.TemporaryDirectory(prefix='test kit ') as tmp:
            base=Path(tmp)/'blank'
            base.mkdir()
            (base/'SHA256SUMS.txt').write_bytes(b'')
            (base/'marker').write_bytes(b'kit')
            calls=[]
            def simulated(cmd,cwd,env,**kwargs):
                self.assertEqual(cmd[:7],[sys.executable,'-I','-S','-B','-X','utf8','offline_job.py'])
                name=cmd[7]
                calls.append(name)
                self.assertTrue(cwd.is_dir())
                self.assertEqual(cwd.parent,Path(env['TMPDIR']))
                self.assertNotIn('LCSC_MCP_TOKEN',env)
                self.assertNotIn('DEEPSEEK_API_KEY',env)
                if name=='release_preview.py':
                    self.assertEqual(Path(cmd[9]),cwd.parent/'wheel-audit')
                    self.assertFalse(Path(cmd[9]).exists())
                    if fault=='timeout':raise subprocess.TimeoutExpired(cmd,10,output=b'partial')
                rc=0
                if name=='finish_review.py':
                    rc=0 if fault=='unexpected-rc' else 2
                    if fault!='missing':
                        dest=cwd/'Joint-unit';dest.mkdir()
                        detail=dict(release=False,merge=False,checks=dict(
                            native=dict(status='MISSING'),customer=dict(status='MISSING'),
                            mixed=dict(layout='MATCH',status='PARTIAL'),
                            transient=dict(nominal=dict(status='PASS')),
                            procurement=dict(open=47,status='INCOMPLETE',approvedForPurchase=False,
                                verifiedSavings=10 if fault=='invented' else None)))
                        (dest/'summary.json').write_text(json.dumps(detail),'utf8')
                if fault=='install' and name=='install.py':rc=1
                return subprocess.CompletedProcess(cmd,rc,stdout=b'test job only')
            with patch.object(batch,'here',base),patch.object(batch.guard,'verify',return_value={'marker':batch.guard.sha(b'kit')}), \
                 patch.object(batch.guard,'BLANK',hashlib.sha256(b'').hexdigest()), \
                 patch.object(batch.subprocess,'run',side_effect=simulated),patch.object(batch,'spice_path',return_value=None), \
                 patch.dict(os.environ,LCSC_MCP_TOKEN='fixture',DEEPSEEK_API_KEY='fixture'), \
                 contextlib.redirect_stdout(io.StringIO()):
                result=batch.main()
            report,=Path(tmp).glob('CostPilot-Check-*/Muse_return_Offline.zip')
            with zipfile.ZipFile(report) as z:
                self.assertIsNone(z.testzip())
                summary=json.loads(z.read('summary.json'))
                self.assertIs(summary['softwarePass'],not fault)
                self.assertIs(summary['release'],False)
                self.assertIsNone(summary['verifiedSavings'])
                if fault=='timeout':
                    raw=z.read('release_preview.py.log')
                    self.assertIn(b'TimeoutExpired',raw)
                    self.assertIn(b'partial',raw)
                    self.assertEqual(summary['failedTasks'],['release_preview.py'])
            self.assertEqual(result,int(bool(fault)))
            if fault=='install':
                self.assertEqual(calls,['install.py'])
            else:
                self.assertEqual(len(calls),20)
                self.assertEqual(len(set(calls)),20)
                self.assertIn('test_modules.py',calls)
                self.assertIn('CostPilot/start.py',calls)
                self.assertEqual(calls[-1],'finish_review.py')
    def test_scratch_and_summary(self):self._exercise()
    def test_install_failure(self):self._exercise('install')
    def test_timeout_keeps_log(self):self._exercise('timeout')
    def test_requires_finish_report(self):self._exercise('missing')
    def test_no_unverified_savings(self):self._exercise('invented')
    def test_blank_kit_must_block(self):self._exercise('unexpected-rc')
    def test_engine_invocation(self):
        with tempfile.TemporaryDirectory(prefix='spice path ') as tmp:
            d=Path(tmp)
            exe=d/'ngspice_con.exe';exe.touch()
            spice=str(exe)
            args=[spice,'-n','-b','test.cir']
            line=subprocess.list2cmdline(args)
            check=offline_job.permitted_engine
            self.assertFalse(check(None,line,tmp,spice,True))
            (d/'test.cir').touch()
            self.assertTrue(check(None,line,tmp,spice,True))
            self.assertTrue(check(spice,line,tmp,spice,True))
            self.assertTrue(check(spice,args,tmp,spice,False))
            self.assertFalse(check(None,args,tmp,spice,False))
            self.assertFalse(check(sys.executable,line,tmp,spice,True))
            self.assertFalse(check(None,line+' extra',tmp,spice,True))
            self.assertFalse(check(spice,[*args[:-1],'other.cir'],tmp,spice,False))
            with self.assertRaises(RuntimeError):offline_job.guard('socket.connect',())
if __name__=='__main__':unittest.main()
