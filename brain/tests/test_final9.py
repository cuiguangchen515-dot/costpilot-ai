import json,tempfile,unittest,zipfile
from copy import deepcopy
from pathlib import Path
import core_tools as c
import rc_sheet,engineering as eng
import review_r42 as r
import test_reopen99


class ReturnChecks(unittest.TestCase):
    def setUp(self):
        case=test_reopen99.Reopen()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.good=case.case()

    def test_report_zip(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'fixture.zip'
            raw=json.dumps(self.good).encode()
            with zipfile.ZipFile(p,'w') as f:
                f.writestr('report.json',raw)
                f.writestr('SHA256SUMS.txt',r.sha(raw)+'  report.json\n')
            result=r.inspect_return(p)
            self.assertEqual(result['reopen'],'REOPEN_DRC_CLEAN')
            self.assertIsNone(result['verifiedSavingsCNY'])
            self.assertFalse(result['release'])

    def test_negative_controls(self):
        for fn in (lambda d:d['confirm'].update(groups=1),
                   lambda d:d['after'].update(stable=False),
                   lambda d:d['confirm']['fills'].update({'1':0}),
                   lambda d:d.update(copySha256='wrong'),
                   lambda d:d.update(closedObserved=False),
                   lambda d:d['tabSamples']['closedObserved'][-1].update(pcbTabs=1),
                   lambda d:d.update(release=True),
                   lambda d:d.update(status='BLOCKED',reason='PCB_STILL_OPEN')):
            mutated=deepcopy(self.good)
            fn(mutated)
            with self.assertRaises(ValueError):
                r.desktop(mutated)

    def test_missing_web(self):
        with self.assertRaisesRegex(ValueError,'INCOMPLETE_WEB'):
            r.web({'review.json':b'{}'})


class FrameChecks(unittest.TestCase):
    def test_generated_and_modified(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'CPAI1_LED_1111111111.epro2'
            c._materialize(c.CATALOG['LED'][0],path)
            d=c.docs(path)
            self.assertTrue(c.sync_new_frame(d,path.stem,verify=True))
            pcb=deepcopy(c.bridge.pcb_of(d))
            changed=deepcopy(d)
            c.sync_new_frame(changed,'NEW')
            self.assertEqual(rc_sheet.frame(changed)[2]['File'],' NEW')
            c.restore_frame(d,changed,'NEW')
            self.assertEqual(d,changed)
            self.assertEqual(c.bridge.pcb_of(changed),pcb)
            rc_sheet.frame(changed)[1]['File']['value']='OLD'
            with self.assertRaisesRegex(ValueError,'FRAME_DRIFT'):
                c.restore_frame(d,changed,path.stem)

    def test_cost_baseline_only_c1(self):
        a,b=[c.docs(c.ROOT/'refs99'/('CP99_'+k+'_RC.epro2')) for k in ('C3A','C5')]
        title=eng.one(v['title'] for _,v in c.items(c.page(b),'META'))
        eng.verify_edit(a,b,'RC','C1',eng.c5_part(),title)
        self.assertEqual(eng.metric(a,'RC'),eng.metric(b,'RC'))
        self.assertFalse(c.sync_new_frame(b,'NEW'))
        self.assertEqual(rc_sheet.frame(b)[0]['File']['value'],title)
