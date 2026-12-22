"""C5.1: negative cases for BOM import and the frozen C5 quote boundary."""
import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape
import engineering as e
import native_bom as b
import rc_offers as offers
import rc_market


class NativeBom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template=Path(__file__).resolve().parents[2]/'refs99'/'CP99_C3A_RC.epro2'
        cls.doc=e.core.docs(cls.template)
        e.amend(cls.doc,'C1',e.c5_part(),'C5_FIXTURE')

    def setUp(self):
        self.rows=[]
        for i,ref in enumerate(('C1','J1','J2','R1'),1):
            a=e.slot(self.doc,ref)[0]
            values=(str(i),'1',a['Name'],ref,a['Origin Footprint'],a['Value'],'','','',a['Supplier'],'yes','yes')
            self.rows.append(dict(zip(b.HEADER,values)))

    def workbook(self,formula=False):
        strings=[]
        xml=[]
        for n,row in enumerate([b.HEADER]+[list(row.values()) for row in self.rows],1):
            xml.append(f'<row r="{n}">')
            for j,value in enumerate(row):
                idx=len(strings)
                strings.append('<si><t>'+escape(value)+'</t></si>')
                extra='<f>1+0</f>' if formula and n==2 and j==1 else ''
                xml.append(f'<c r="{chr(65+j)}{n}" t="s">{extra}<v>{idx}</v></c>')
            xml.append('</row>')
        blob=io.BytesIO()
        ns=b.NS[1:-1]
        with zipfile.ZipFile(blob,'w') as z:
            z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}"><sheets><sheet name="BOM_C5_FIXTURE_A"/></sheets></workbook>')
            z.writestr('xl/sharedStrings.xml',f'<sst xmlns="{ns}">'+''.join(strings)+'</sst>')
            z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}"><sheetData>'+''.join(xml)+'</sheetData></worksheet>')
        return blob.getvalue()

    def test_mapping(self):
        rows=b.read_rows(self.workbook(),'C5_FIXTURE')
        mapped=b.reconcile(self.doc,rows)
        self.assertEqual(mapped[0]['manufacturer_part'],'C0603C153K1RACTU')
        self.assertEqual(mapped[0]['supplier_part'],'C2170129')
        self.assertEqual(mapped[0]['code_origin'],'Supplier')
        self.assertEqual(mapped[3]['supplier_part'],'C859094')
        for part in mapped[1:3]:
            self.assertEqual(part['status'],'UNBOUND')
            self.assertEqual(part['manufacturer_part']+part['supplier_part'],'')
        csv_rows=list(csv.DictReader(io.StringIO(b.export_csv(dict(rows=mapped)).decode('utf-8-sig'))))
        self.assertEqual(len(csv_rows),4)

    def test_old_part_and_drift(self):
        for field,val in [('Value','GRM188R72A153MAC4D'),('Supplier','C6261804'),
                          ('Footprint','wrong'),('Quantity','2'),('Add into BOM','no'),
                          ('Convert to PCB','no'),('Comment','alias'),('Manufacturer Part','other'),
                          ('Supplier Part','C6261804'),('Designator','J2')]:
            with self.subTest(field=field),self.assertRaises(ValueError):
                b.reconcile(self.doc,[dict(self.rows[0],**{field:val})]+self.rows[1:])

    def test_unbound_not_promoted(self):
        self.rows[1]['Supplier Part']='C5242275'
        with self.assertRaisesRegex(ValueError,'CONFLICT'):b.reconcile(self.doc,self.rows)

    def test_other_design(self):
        with self.assertRaisesRegex(ValueError,'PROJECT'):b.read_rows(self.workbook(),'C3A')

    def test_formula(self):
        with self.assertRaisesRegex(ValueError,'FORMULA'):b.read_rows(self.workbook(True),'C5_FIXTURE')

    def test_inactive_duplicate(self):
        result=b.legacy_binding(self.doc)
        self.assertEqual(len(result['unusedLegacySymbols']),1)
        self.assertNotEqual(result['activeSymbol'],result['unusedLegacySymbols'][0]['symbol'])

    def test_missing(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,'COUNT'):b.read_rows(self.workbook(),'C5_FIXTURE')

    def test_truncated(self):
        with self.assertRaisesRegex(ValueError,'FORMAT'):b.read_rows(self.workbook()[:200],'C5_FIXTURE')

    def test_no_quote_transfer(self):
        base=offers.inspect(self.template)
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            with self.assertRaisesRegex(ValueError,'C3A_ONLY'):
                rc_market.screen(dict(base,sha256=offers.C5),folder)
            # Even a complete C3A ledger must fail if submitted against C5.
            ledger=list(csv.DictReader(io.StringIO(offers.template(base).decode('utf-8-sig'))))
            for row in ledger:
                for field in offers.INPUT:row[field]='test'
            output=io.StringIO()
            writer=csv.DictWriter(output,fieldnames=offers.FIELDS)
            writer.writeheader()
            writer.writerows(ledger)
            other=dict(sha256=offers.C5,rows=[dict(row,sha256=offers.C5,design='c5') for row in base['rows']])
            with self.assertRaisesRegex(ValueError,'BOM_DRIFT'):
                offers.compare(other,output.getvalue().encode(),None,folder)
