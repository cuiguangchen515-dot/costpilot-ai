"""Active BOM and archived checks must stay separate."""
import unittest
from unittest.mock import patch
import materials99 as m
import engineering as e


class Materials99(unittest.TestCase):
    def setUp(self):
        self.doc=e.core.docs(e.core.ROOT/'refs99'/'CP99_C5_RC.epro2')
        self.info=m.inspect(self.doc,'RC')

    def test_references(self):
        prior=e.core.docs(e.core.ROOT/'refs99'/'CP99_C3A_RC.epro2')
        self.assertEqual(m.reference(prior)['case'],'C3A')
        self.assertEqual(self.info['reference']['case'],'C5')
        self.assertFalse(self.info['reference']['nativeDRCInherited'])
        e.items(e.core.bridge.pcb_of(self.doc),'LINE')[0][1]['width']=9999
        self.assertIsNone(m.reference(self.doc))

    def test_candidates_do_not_bind(self):
        self.assertEqual(self.info['unbound'],['J1','J2'])
        self.assertEqual(len(self.info['connectors']),2)
        for r in self.info['connectors']:
            self.assertTrue(r['fit']['dimensionMatch'])
            self.assertIsNone(r['supplierCode'])
            self.assertEqual(r['binding'],'UNBOUND')
        self.assertFalse(self.info['allowPurchase'])
        self.assertFalse(self.info['release'])

    def test_ladder(self):
        obs=self.info['observation']
        self.assertEqual(m.evaluate_lot(obs,3)['minimumLotCNY'],'5.7400')
        bulk=m.evaluate_lot(obs,900)
        self.assertEqual(bulk['lowestDisplayQty'],1000)
        self.assertEqual(bulk['potentialDifferenceCNY'],'5.9600')
        self.assertIsNone(bulk['verifiedSavingsCNY'])
        self.assertIsNone(m.evaluate_lot(obs,1401))
        for n in (0,True,1.25,10000):
            with self.assertRaisesRegex(ValueError,'QUANTITY'):
                m.evaluate_lot(obs,n)

    def test_no_stale_price(self):
        original=e.slot
        def changed(doc,ref):
            fields,*rest=original(doc,ref)
            if ref=='R1':fields=dict(fields,Supplier='UNBOUND')
            return (fields,*rest)
        with patch.object(e,'slot',changed):
            self.assertNotIn('observation',m.inspect(self.doc,'RC'))

    def test_other_family(self):
        other=m.inspect(self.doc,'OTHER')
        self.assertIsNone(other['reference'])
        self.assertNotIn('observation',other)
        self.assertEqual(other['connectors'],[])
