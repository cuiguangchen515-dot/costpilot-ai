"""C5 opt-in capacitor swap. Original part and price claims stay separate."""
from pathlib import Path
import tempfile
from copy import deepcopy
import unittest
import engineering as e
import rc_sheet
from editor import Editor
from reprice import changes


class SameNominal(unittest.TestCase):
    def setUp(self):
        self.path=Path(__file__).resolve().parents[2]/'refs99/CP99_C3A_RC.epro2'
        self.data=self.path.read_bytes()
        self.editor=Editor('RC',self.path.name,self.data)

    def preview(self,text):
        return self.editor.run(dict(op='preview',version=self.editor.version,text=text))

    def swap(self,mpn='C0603C153K1RACTU'):
        r=self.preview('将 C1 的型号换为 '+mpn)
        self.assertEqual(r['status'],'PREVIEW')
        return self.editor.run(dict(op='apply',version=self.editor.version,ticket=r['ticket']))

    def test_opt_in(self):
        for text in ('C1 改为 15nF','C1=15.0纳法'):
            self.assertEqual(self.preview(text)['status'],'NEEDS_INPUT')
        for text in ('C1 改为 C2170129','C1 改为 未知型号','R1=切换','R1=C0603C153K1RACTU'):
            self.assertEqual(self.preview(text)['status'],'UNSUPPORTED')
        self.assertEqual(self.editor.stack[-1].data,self.data)

    def test_geometry_readback(self):
        state=self.swap()
        self.assertEqual(state['status'],'APPLIED')
        self.assertTrue(state['file'].startswith('CP99_C5_RC_'))
        self.assertFalse(state['history'][0]['candidate']['allowPurchase'])
        self.assertEqual(state['nativeDRC'],'NOT_RUN')
        old=e.core.docs(self.path)
        with tempfile.TemporaryDirectory() as tmp:
            new=e.core.docs(self.editor.stack[-1].write(Path(tmp)))
        self.assertEqual(e.metric(old,'RC'),e.metric(new,'RC'))
        self.assertEqual(rc_sheet.audit(old),rc_sheet.audit(new))
        self.assertEqual(e.triple(e.slot(new,'C1')[0]),e.c5_part())
        self.assertEqual(e.footprint(old,e.slot(old,'C1')[0]),e.footprint(new,e.slot(new,'C1')[0]))
        self.assertEqual(changes(self.editor)['changes'][0]['next']['Supplier'],'C2170129')
        damaged=deepcopy(new)
        e.items(e.core.bridge.pcb_of(damaged),'LINE')[0][1]['width']=9999
        with self.assertRaisesRegex(ValueError,'UNRELATED_DRIFT'):
            e.verify_edit(old,damaged,'RC','C1',e.c5_part(),Path(state['file']).stem)

    def test_undo_and_reverse(self):
        self.swap()
        self.assertEqual(self.preview('C1=15nF')['status'],'NEEDS_INPUT')
        state=self.swap('GRM188R72A153MAC4D')
        self.assertEqual(state['graph']['parts']['C1']['supplier'],'C6261804')
        self.assertEqual(changes(self.editor)['changes'],[])
        for version in (2,3):
            self.assertEqual(self.editor.run(dict(op='undo',version=version))['status'],'ROLLED_BACK')
        self.assertEqual(self.editor.stack[-1].data,self.data)

    def test_no_scope_extension(self):
        legacy=e.core.docs(e.core.HERE/'templates/CP73_RC_NATIVE.epro2')
        self.assertNotIn(e.c5_part(),e.choices(legacy,'RC','C1'))
        self.assertNotIn(e.c5_part(),e.choices(e.core.docs(self.path),'RC','R1'))
