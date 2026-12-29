"""Check verified C4 observations, inventory and quote rejection."""
import tempfile
import unittest
from pathlib import Path
import rc_market as m
import rc_offers as rc


class Market(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review=m.snapshot()
        cls.base=rc.inspect(Path(__file__).resolve().parents[2]/'refs99/CP99_C3A_RC.epro2')
        cls.shape=m.dimensions(cls.base['connectorPadsMm'],cls.review['drawing'])

    def observed(self,index,n):
        item=self.review['observations'][index]
        fixed=next(r for r in self.base['rows'] if r['refs']==item['refs'])
        return m.line(item,n,fixed,self.shape)

    def test_land_pattern(self):
        diff=self.shape['designMinusDrawingMm']
        self.assertEqual(diff,dict(pitch=0,longSide=-0.66,shortSide=-0.02,
                                  transverseCenters=0.14,transverseSpan=-0.52))
        self.assertFalse(self.shape['dimensionMatch'])
        self.assertEqual(self.shape['pinOrder'],'UNVERIFIED')

    def test_three_boards(self):
        line=self.observed(0,3)
        self.assertEqual((line['roundedQty'],line['excess'],line['observedSubtotalCNY']),(100,97,'5.7400'))
        self.assertFalse(line['quoteEligible'])
        self.assertIn('TAX_UNKNOWN',line['blockers'])

    def test_price_break_after_rounding(self):
        self.assertEqual(self.observed(0,900)['observedSubtotalCNY'],'51.6600')
        self.assertEqual(self.observed(0,901)['observedSubtotalCNY'],'45.7000')
        self.assertEqual(self.observed(0,1400)['observedSubtotalCNY'],'63.9800')
        self.assertIsNone(self.observed(0,1401)['observedSubtotalCNY'])

    def test_unusable_lines(self):
        for index,qty,reason in [(1,3,'REFERENCE_ONLY'),(2,10,'LAND_PATTERN_DIFF')]:
            line=self.observed(index,3)
            self.assertEqual(line['roundedQty'],qty)
            self.assertIsNone(line['observedSubtotalCNY'])
            self.assertIn(reason,line['blockers'])

    def test_known_pdfs_are_not_qualified_quotes(self):
        for digest in self.review['proof'].values():
            with self.assertRaisesRegex(ValueError,'REFERENCE_ONLY|TAX_CONFIRMED'):
                m.check_prior_evidence({'evidence':digest},self.review)

    def test_mismatched_connector(self):
        for field,value in [('supplier_code','C5242275'),('confirmed_mpn','x6512wvs-02h-c60d48-e100r1'),
                            ('mapping_evidence',self.review['proof']['mapJ.pdf'])]:
            row=dict(refs='J1 J2',supplier_code='C100',confirmed_mpn='TEST',mapping_evidence='x',evidence='y')
            row[field]=value
            with self.assertRaisesRegex(ValueError,'CONNECTOR_LAYOUT'):
                m.check_prior_evidence(row,self.review)

    def test_invalid_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for n in [0,-1,1.4,True,100000]:
                with self.assertRaisesRegex(ValueError,'BOARD_COUNT'):m.screen(self.base,p,n)
            with self.assertRaisesRegex(ValueError,'C3A_ONLY'):m.screen(dict(sha256='wrong'),p)
            with self.assertRaisesRegex(ValueError,'PROOF_FILE'):m.screen(self.base,p)
            (p/'A_R1.pdf').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'PROOF_CHANGED'):m.screen(self.base,p)
