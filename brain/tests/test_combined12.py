import hashlib,tempfile,unittest
from datetime import date
from pathlib import Path
import compare12 as cost
import core_tools as c
import review_r42 as r
from editor import Editor
from reprice import changes

class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'CPAI1_RC_base.epro2'
            c._materialize(c.CATALOG['RC'][0],p)
            cls.data=p.read_bytes()
            cls.name=p.name
    def setUp(self):
        self.ed=Editor('RC',self.name,self.data)
    def preview(self,text):
        return self.ed.run(dict(op='preview',text=text,version=0))
    def test_rollback(self):
        a=self.preview('C1 换成 10nF，并且把 R1 改为 68kΩ')
        b=self.ed.run(dict(op='apply',version=0,ticket=a['ticket']))
        self.assertEqual(b['version'],1)
        self.assertEqual(len(changes(self.ed)['changes']),2)
        self.assertEqual(self.ed.run(dict(op='apply',version=0,ticket=a['ticket']))['reason'],'STALE_EDIT')
        self.ed.run(dict(op='undo',version=1))
        self.assertEqual(self.ed.stack[-1].data,self.data)
    def test_atomic_failure(self):
        for other in ('R1改为10kΩ','去掉C1','C1改为10kΩ','C1改为10nF，删除J1','','C1改为10'):
            r=self.preview('R1改为68kΩ，同时'+other)
            self.assertNotIn('ticket',r)
            self.assertIsNone(self.ed.pending)
            self.assertEqual(self.ed.stack[-1].data,self.data)
            self.assertEqual(self.ed.version,0)
    def test_stale_history(self):
        t=self.preview('R1改为68kΩ，同时C1改为10nF')['ticket']
        self.ed.run(dict(op='apply',version=0,ticket=t))
        self.ed.plans[0]['steps'][1]['source']='wrong'
        with self.assertRaisesRegex(ValueError,'STALE_PLAN'):
            changes(self.ed)
    def test_copy_limits(self):
        opt=dict(op='optimize',version=0,sha256=self.ed.stack[-1].digest)
        self.assertEqual(self.ed.run(dict(opt,sha256='bad'))['reason'],'STALE_EDIT')
        self.assertEqual(self.ed.run(dict(opt,op='compose'))['reason'],'COMBINATION_UNSUPPORTED')
        self.assertEqual(self.ed.run(opt)['sha256'],opt['sha256'])
    def test_web_media(self):
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS_STATE'):
            r.web({'open.pdf':b'a','open.png':b'b'})
        files={n+'.pdf':b'%PDF-'+b'x'*1300 for n in ('open','closed','reopened','drc1','drc2')}
        files.update({k:b'a' for k in ('before.epro2','after.epro2','pcb.enet','schematic.enet','notes.md')})
        files['pcb.png']=bytes.fromhex('89504e470d0a1a0a')+b'x'*1200
        with self.assertRaisesRegex(ValueError,'DUPLICATE_SCREEN'):
            r.web(files)

class Paired(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        def proof(tag):
            data=('SYNTHETIC '+tag).encode()
            key=hashlib.sha256(data).hexdigest()
            (self.folder/key).write_bytes(data)
            return key
        self.day=date(2026,12,23)
        self.data=cost.rows(cost.template())[1]
        for row in self.data:
            ch=row['channel']
            row.update(confirmed_mpn=row['confirmed_mpn'] or 'EXAMPLE-ONLY',supplier_code=row['supplier_code'] or 'C98765',
              mapping_evidence=proof('map'),seller='TEST-'+ch,quote_date=str(self.day),valid_to=str(self.day),
              evidence=proof(ch),unit_CNY='0.2' if row['design']=='c3a' and row['refs']=='C1' else '0.1',
              price_break_qty='1',MOQ='1',pack_multiple='1',extra_CNY='0',tax_basis='CNY_TAX_INCLUDED',
              stock_qty='10',shipping_CNY='4',delivery_basis='TEST')
    def run_pair(self):
        return cost.compare(cost.encode(self.data),self.day,self.folder)
    def test_pricing(self):
        result=self.run_pair()
        self.assertEqual(result['scenarios'][0]['differenceCNY'],'0.3000')
        self.assertEqual(result['scenarios'][0]['baselineCNY'],'5.5000')
        self.assertIsNone(result['verifiedSavingsCNY'])
        self.assertFalse(result['release'])
    def test_lot(self):
        self.data[4]['MOQ']='5'
        self.data[4]['pack_multiple']='3'
        self.assertEqual(self.run_pair()['scenarios'][0]['differenceCNY'],'0.9000')
    def test_blank(self):
        self.assertEqual(cost.compare(cost.template())['status'],'INCOMPLETE')
    def test_drift_blocked(self):
        for key,value in [('shipping_CNY','9'),('unit_CNY','2'),('tax_basis','EXCL'),('quote_date','2026-12-21'),
                ('stock_qty','4'),('delivery_basis','OTHER'),('MOQ','10'),('price_break_qty','100'),
                ('evidence','a1'*32),('supplier_code','C99991')]:
            with self.subTest(field=key):
                old=self.data[0][key]
                self.data[0][key]=value
                with self.assertRaises(ValueError):
                    self.run_pair()
                self.data[0][key]=old
    def test_changed_proof(self):
        (self.folder/self.data[0]['evidence']).write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError,'EVIDENCE_CHANGED'):
            self.run_pair()
