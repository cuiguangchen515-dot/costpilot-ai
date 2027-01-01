"""Checks on the actual acceptance kit. No customer, approval or images generated."""
from pathlib import Path
import sys, tempfile,json,shutil,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import finish_review as f
import aht20_model as model
import procurement

class Checks(unittest.TestCase):
    def test_old_layout_rejected(self):
        old=json.loads((HERE/'Reference/previous_board.json').read_bytes())
        with self.assertRaisesRegex(ValueError,'UNDER_VIA'):model.assess(old)
        old['vias']=[]
        with self.assertRaisesRegex(ValueError,'UNDER_TRACK'):model.assess(old)
        spec,now,source=f.board(HERE)
        self.assertNotEqual(old['digest'],now['digest'])
        self.assertEqual(model.assess(now)['devices'][0]['clearance']['status'],'CLEAR')
        self.assertEqual(f.cb.digest(json.loads((HERE/'RFQ_RC/input.json').read_bytes())),procurement.RC)
    def test_missing_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            shutil.copytree(HERE/'Mixed',home/'Mixed')
            (home/'Native').mkdir()
            result=f.native(home,home)
            self.assertEqual(result['status'],'MISSING')
            self.assertEqual(len(result['missing']),9)
            self.assertFalse((home/'NativeReview.zip').exists())
            (home/'Mixed'/f.board(home)[1]['filename']).write_bytes(b'invalid')
            with self.assertRaisesRegex(ValueError,'摘要变化'):f.board(home)
    def test_cross_board_records(self):
        spec,b,_=f.board(HERE)
        form=f.de.evidence_form(dict(digest=b['digest']))
        form.update(project=Path(b['filename']).stem,sourceSHA256=b['sha256'],importWarnings=None)
        files={k:b'' for k in f.SHOTS}
        files['record.json']=f.de.pack(dict(form,project='CP_GEN_B82F396BD718'))
        with self.assertRaisesRegex(ValueError,'指纹'):f.de.validate_evidence(files,form)
        files['record.json']=f.de.pack(dict(form,editor='TEST',reviewer='TEST',firstTime='2026-12-31 09:00:00',
            secondTime='2026-12-31 09:00:00'))
        with self.assertRaisesRegex(ValueError,'须晚于'):f.de.validate_evidence(files,form)
    def test_intake_not_signoff(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            for k in ['switch.json','closeout/divider.json','Mixed/input.json','RFQ_RC/input.json','RFQ/input.json']:
                (home/k).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(HERE/k,home/k)
            customer=home/'Customer'
            customer.mkdir()
            self.assertEqual(f.customer(home)['status'],'MISSING')
            switch=json.loads((home/'switch.json').read_bytes())
            (customer/'project.csv').write_bytes(switch.pop('csv').encode())
            (customer/'request.json').write_bytes(f.de.pack(dict(switch,qty=500,change='把 R1 从 10k 改成 4.7k')))
            with self.assertRaisesRegex(ValueError,'样例重复'):f.customer(home)
            (customer/'project.csv').write_bytes((customer/'project.csv').read_bytes().replace(b'R2,10k',b'R2,12k'))
            a=f.customer(home)
            self.assertEqual(a['status'],'PREFLIGHT_ONLY')
            self.assertEqual(a['run'],'NOT_STARTED')
            self.assertNotEqual(a['before'],a['after'])
            archived=f.cb.modules(['sensor','led','uart'])
            (customer/'project.csv').write_bytes(archived.pop('csv').encode())
            (customer/'request.json').write_bytes(f.de.pack(dict(archived,width=58,change='把 R4 从 1k 改成 2k')))
            with self.assertRaisesRegex(ValueError,'样例重复'):f.customer(home)
            self.assertFalse((home/'CustomerRehearsal.zip').exists())
    def test_customer_rehearsal_and_no_auto_acceptance(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            for k in ['switch.json','closeout/divider.json','Mixed/input.json','RFQ_RC/input.json','RFQ/input.json']:
                (home/k).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(HERE/k,home/k)
            customer=home/'Customer'
            customer.mkdir()
            (customer/'project.csv').write_text(f.cb.HEADER+'''
J1,PROBE,HDR2,SIG RET,4,12,90
R9,12k,0603,SIG MON,,,
C7,100n,0603,MON RET,,,
J2,OUT,HDR2,MON RET,35,12,90''',encoding='utf8')
            (customer/'request.json').write_bytes(f.de.pack(dict(width=39,height=24,qty=60,change='把 R9 从 12k 改成 15k')))
            a=f.customer(home,home)
            self.assertEqual((a['status'],a['run'],a['native']),('REHEARSAL_ONLY','NOT_STARTED','NOT_RUN'))
            self.assertEqual(a['simulation'],['NO_MODEL','NO_MODEL'])
            self.assertTrue(a['staleQuoteRejected'])
            self.assertIsNone(a['verifiedSavings'])
            self.assertTrue((home/'CustomerRehearsal.zip').is_file())
if __name__=='__main__':unittest.main()
