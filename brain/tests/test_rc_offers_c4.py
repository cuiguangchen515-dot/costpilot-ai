"""Offline C4 regression on the exact C3A archive. All quote inputs here are synthetic."""
import csv
from datetime import date
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
import rc_offers as rc


class C4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=Path(__file__).resolve().parents[2]/'refs99'/'CP99_C3A_RC.epro2'
        cls.report=rc.inspect(path)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.proof=self.root/'proof'
        self.proof.mkdir()
        self.csv=self.root/'input.csv'
        self.out=self.root/'test.zip'
        self.day=date(2026,12,22)
        self.rows=list(csv.DictReader(io.StringIO(rc.template(self.report).decode('utf-8-sig'))))
        for r in self.rows:
            ch=r['channel']
            r.update(confirmed_mpn=r['confirmed_mpn'] or 'FIXTURE-2P', supplier_code=r['supplier_code'] or 'C98765',
                     mapping_evidence='parts.pdf', seller='TEST-'+ch,quote_date='2026-12-22',
                     valid_to='2026-12-22',evidence=ch+'.pdf',unit_CNY='0.10' if ch=='A' else '0.05',
                     price_break_qty='1',MOQ='1',pack_multiple='1',extra_CNY='0',tax_basis='CNY_TAX_INCLUDED')
        for name in ('A.pdf','B.pdf','parts.pdf'):
            (self.proof/name).write_bytes(b'%PDF-1.7 test fixture '+name.encode())

    def run_case(self):
        with self.csv.open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=rc.FIELDS)
            writer.writeheader()
            writer.writerows(self.rows)
        return rc.collect(self.report,self.csv,self.day,self.out)

    def test_exact_archive(self):
        r=self.report
        self.assertEqual(r['sha256'],rc.C3A)
        self.assertEqual(r['nativeChannels'],dict(J1='$1ie2',R1='$1ie3',C1='$1ie4',J2='$1ie5'))
        self.assertEqual(r['unboundRefs'],['J1','J2'])
        self.assertEqual(r['idealHz'],1061.033)
        self.assertEqual([(p['x'],p['y']) for p in r['connectorPadsMm']],[(-1.655,1.27),(1.655,-1.27)])

    def test_round_trip(self):
        result=self.run_case()
        self.assertFalse(result['optimizationEligible'] or result['release'] or result['allowPurchase'])
        self.assertIsNone(result['verifiedSavingsCNY'])
        self.assertEqual(result['bMinusACNY'],'-0.6000')
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(len(z.namelist()),5)
            z.extractall(self.root/'check')
        p=self.root/'check'
        second=rc.compare(self.report,(p/'offers.csv').read_bytes(),self.day,p/'evidence')
        self.assertEqual(second['ledgerSha256'],result['ledgerSha256'])
        with self.assertRaises(FileExistsError):self.run_case()

    def test_blank(self):
        self.rows[0]['confirmed_mpn']=''
        self.rows[4]['unit_CNY']=''
        x=self.run_case()
        self.assertEqual(x['missing'],[[2,'confirmed_mpn'],[6,'unit_CNY']])
        self.assertFalse(self.out.exists())

    def test_filename_boundaries(self):
        for name in ('../outside.pdf','A.pdf:extra','NUL.pdf','C:/img.png','absent.png','A.cmd'):
            self.rows[0]['evidence']=name
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'PROOF_'):self.run_case()
        self.assertFalse(self.out.exists())

    def test_renamed_duplicate(self):
        (self.proof/'B.pdf').write_bytes((self.proof/'A.pdf').read_bytes())
        with self.assertRaisesRegex(ValueError,'REUSED_QUOTE'):self.run_case()
        self.assertFalse(self.out.exists())

    def test_other_specs_rejected(self):
        for key,value in [('qty_boards','5'),('nominal','68k'),('sha256','stale'),('required_qty','5'),
                          ('confirmed_mpn','OTHER'),('supplier_code','C99')]:
            row=self.rows[2]
            self.rows[2]=dict(row,**{key:value})
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'BOM_DRIFT|PART_MISMATCH'):self.run_case()
            self.rows[2]=row
        self.assertFalse(self.out.exists())
