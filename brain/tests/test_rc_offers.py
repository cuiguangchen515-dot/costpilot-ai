import csv
from datetime import date
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
import rc_offers as rc


class SameBoard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.today = date(2026,12,22)
        def evidence(name):
            content = name.encode()
            digest = hashlib.sha256(content).hexdigest()
            (self.root/digest).write_bytes(content)
            return digest
        self.data = dict(rows=[],release=False,optimizationEligible=False)
        for ref,code in [('J1 J2','UNBOUND'),('R1','C100'),('C1','C101')]:
            for channel in 'AB':
                self.data['rows'].append(dict(sha256='mock', design='test',qty_boards='3',refs=ref,
                    required_qty='6' if ref.startswith('J') else '3', nominal='test',
                    model='generic' if code=='UNBOUND' else ref,design_supplier_id=code,channel=channel))
        self.rows = list(csv.DictReader(io.StringIO(rc.template(self.data).decode('utf-8-sig'))))
        for r in self.rows:
            a = r['channel']=='A'
            r.update(confirmed_mpn=r['confirmed_mpn'] or 'TEST-MPN', supplier_code=r['supplier_code'] or 'C102',
                mapping_evidence=evidence('test catalog'),seller='fixture '+r['channel'],
                quote_date='2026-12-22',valid_to='2026-12-22',evidence=evidence(r['channel']),
                unit_CNY='0.05' if a else '0.10', price_break_qty='1',MOQ='1',pack_multiple='1',
                extra_CNY='0',tax_basis='CNY_TAX_INCLUDED')

    def compare(self):
        output = io.StringIO()
        w = csv.DictWriter(output,fieldnames=rc.FIELDS)
        w.writeheader()
        w.writerows(self.rows)
        return rc.compare(self.data,output.getvalue().encode(),self.today,self.root)

    def test_exact_decimal_moq_and_pack(self):
        self.rows[0].update(MOQ='9',pack_multiple='4',extra_CNY='0.015')
        r=self.compare()
        self.assertEqual(r['lines'][0]['buy'],12)
        self.assertEqual((r['aCNY'],r['bCNY'],r['bMinusACNY']),('0.9150','1.2000','0.2850'))
        self.assertFalse(r['release'] or r['optimizationEligible'])
        self.assertIsNone(r['verifiedSavingsCNY'])

    def test_drift_and_evidence(self):
        for attr,value in [('sha256','other'),('refs','J1'),('qty_boards','9'),('required_qty','9'),
               ('supplier_code','C103'),('confirmed_mpn','other'),('unit_CNY','0'),('unit_CNY','1e9'),
               ('unit_CNY','NaN'),('unit_CNY',''),('price_break_qty','7'),('pack_multiple','0'),
               ('valid_to','2026-12-21'),('quote_date','2026-12-21'),('tax_basis','EXCLUDED'),
               ('evidence',self.rows[1]['evidence']),('mapping_evidence','x'),('seller','fixture B')]:
            with self.subTest(attr=attr),self.assertRaises(ValueError):
                old=self.rows[0]
                try:
                    self.rows[0]=dict(old,**{attr:value})
                    self.compare()
                finally:self.rows[0]=old

    def test_duplicate_and_missing(self):
        row=self.rows.pop()
        with self.assertRaisesRegex(ValueError,'INCOMPLETE_PAIR'):self.compare()
        self.rows.extend([row,row])
        with self.assertRaisesRegex(ValueError,'DUPLICATE_ROW'):self.compare()

    def test_untrusted_files(self):
        p=self.root/self.rows[1]['evidence']
        p.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'EVIDENCE_CHANGED'):self.compare()
        with self.assertRaisesRegex(ValueError,'UNREVIEWED_ARCHIVE'):rc.inspect(p)
        p.unlink()
        with self.assertRaisesRegex(ValueError,'EVIDENCE_FILE'):self.compare()
