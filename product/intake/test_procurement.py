"""Only synthetic responses in temporary folders. No writes to the delivered baseline."""
import csv, json, tempfile, shutil, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import procurement as p
from quote_desk import rows, COLUMNS
from html.parser import HTMLParser

class TestProcurement(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        self.base=self.d/'RFQ_RC'
        self.runtime=HERE/'CostPilot'
        self.box=self.d/'Inbox'
        for folder in [self.base,self.box]:
            (folder/'proof').mkdir(parents=True)
        for name in ['parts.csv','stock.csv','fees.csv','input.json']:
            shutil.copyfile(HERE/'RFQ_RC'/name,self.base/name)
        self.day=p.desk.s.today()
        self.db=p.catalog()
        self.prices=[list(row[:3])+[self.day,self.day,'是','500','1','1','1:0.01','stock.csv','0']
                     for row in rows(self.base,'stock')]
        self.fees=[[t,'100',self.day,self.day,'是','TEST','TEST','4','10',str(10+i),'0','0',str(27+i),'pcb.csv|smt.csv','TEST-'+str(i)]
                   for i,t in enumerate(p.TIERS)]
        for name in ('stock','pcb','smt'):
            (self.box/'proof'/(name+'.csv')).write_bytes(('SYNTHETIC ONLY '+name+'\n').encode()*6)
    def save(self,kind,data,folder=None,spare=True):
        with ((folder or self.box)/(kind+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            w.writerow(COLUMNS[kind].split()+(['备损件数'] if kind=='stock' and spare else []))
            w.writerows(data)
    def complete(self):
        self.save('parts',[list(r[:-1])+['是'] for r in rows(self.base,'parts')],self.base)
        self.save('fees',self.fees)
        self.save('stock',self.prices)
    def process(self):
        with tempfile.TemporaryDirectory() as t:
            st=Path(t)
            refs,changed=p.merge(self.base,self.box,st,self.db)
            return p.summarize(st,refs,changed,self.db)
    def test_untouched(self):
        result=self.process()
        self.assertEqual(len(result['quote']['missing']),47)
        self.assertIsNone(result['totals'])
        self.assertEqual(len(result['items']),8)
        for t in p.TIERS:self.assertEqual(sum(r['required'] for r in result['items'] if t in r['tiers']),700)
        self.assertEqual([r['required'] for r in result['items'] if r['code']=='C116693'],[200])
    def test_partial_and_preservation(self):
        before=(self.base/'stock.csv').read_bytes()
        self.save('stock',self.prices[:1])
        a=self.process()
        self.assertEqual(len(a['quote']['missing']),46)
        self.assertIsNone(a['totals'])
        self.assertEqual(before,(self.base/'stock.csv').read_bytes())
        self.assertEqual(a['responses'],[self.prices[0][0]])
    def test_cost_split_and_no_autosign(self):
        self.complete()
        a=self.process()
        self.assertEqual(a['quote']['status'],'PENDING_REVIEW')
        self.assertEqual([t['common'] for t in a['totals']],[600,600,600])
        self.assertEqual([t['total'] for t in a['totals']],[2700,2800,2900])
        self.assertEqual([t['c1'] for t in a['totals']],[100]*3)
        self.assertIsNone(a['quote']['verifiedSavings'])
        self.assertFalse(a['approvedForPurchase'] or a['release'])
    def test_packing_spares_and_variant(self):
        r=next(r for r in self.prices if r[0]=='C116693')
        r[8:10]=['40','1:0.01|240:0.005']
        r[11]='3'
        next(r for r in self.prices if r[0]=='C2846678')[9]='1:0.015'
        for row,v in zip(self.fees,['26.20','27.70','28.20']):row[12]=v
        self.complete()
        a=self.process()
        self.assertEqual([t['common'] for t in a['totals']],[520]*3)
        self.assertEqual(a['quote']['reconciliation']['C1'],[50,0])
        self.assertEqual(a['quote']['reconciliation']['@assembly'],[100,200])
    def test_condition_and_price_rejections(self):
        self.complete()
        for kind,row,col,v in [('fees',self.fees,6,'Other'),('fees',self.fees,5,'different'),
                               ('fees',self.fees,7,'1'),('fees',self.fees,12,'29.00'),
                               ('stock',self.prices,5,'否'),('stock',self.prices,3,'2000-01-01'),
                               ('stock',self.prices,6,'50')]:
            with self.subTest(kind=kind,col=col):
                old=row[0][col];row[0][col]=v
                self.save(kind,row)
                a=self.process()
                self.assertEqual(a['quote']['status'],'INCOMPLETE')
                self.assertIsNone(a['totals'])
                row[0][col]=old;self.save(kind,row)
    def test_duplicate_or_relabel(self):
        r=self.prices[0]
        for data in [[r,r],[[*r[:1],'IMPOSTOR',*r[2:]]],[[*r[:2],'https://example.com',*r[3:]]],
                     [[*r[:10],'../a.csv','0']],[[*r[:-1],'']]]:
            self.save('stock',data)
            with self.assertRaises(ValueError):self.process()
        self.save('stock',[r[:-1]],spare=False)
        with self.assertRaises(ValueError):self.process()
    def test_supplier_cannot_mark_fit(self):
        self.save('parts',[])
        with self.assertRaises(ValueError):self.process()
    def test_same_name_different_evidence(self):
        self.complete()
        (self.base/'proof/stock.csv').write_bytes(b'x'*100)
        with self.assertRaisesRegex(ValueError,'同名'):self.process()
    def test_missing_proof(self):
        self.fees[1][13]='no.pdf'
        self.complete()
        with self.assertRaisesRegex(ValueError,'缺少原件'):self.process()
    def test_swapped_tiers(self):
        items=[list(x) for x in rows(self.base,'parts')]
        a,b=[r for r in items if r[1]=='C1'][:2]
        a[4:7],b[4:7]=b[4:7],a[4:7]
        self.save('parts',items,self.base)
        with self.assertRaises(ValueError):self.process()
    def test_split_batches(self):
        self.complete()
        batch=self.box/'batch-2'
        (batch/'proof').mkdir(parents=True)
        self.save('stock',self.prices[:4])
        self.save('stock',self.prices[4:],batch)
        (self.box/'proof/stock.csv').rename(batch/'proof/stock.csv')
        self.assertEqual(self.process()['quote']['status'],'PENDING_REVIEW')
        self.save('stock',[self.prices[0]],batch)
        with self.assertRaisesRegex(ValueError,'重复'):self.process()
    def test_decline_placeholder_conditions(self):
        for fee in self.fees:fee[5]='待供应商确认'
        self.complete()
        self.assertIsNone(self.process()['totals'])
    def test_reopen_report(self):
        out,status=p.run(self.d,self.runtime)
        self.assertEqual(status,'INCOMPLETE')
        before=(out/'index.html').read_bytes()
        self.complete()
        out2,status=p.run(self.d,self.runtime)
        self.assertEqual(status,'PENDING_REVIEW')
        self.assertNotEqual(out,out2)
        self.assertEqual((out/'index.html').read_bytes(),before)
        self.assertTrue((out2/'compare.csv').is_file())
        self.assertFalse(json.loads((out2/'review.json').read_bytes())['release'])
    def test_plant_register_and_html(self):
        (self.d/'Parts').mkdir()
        g=p.greenhouse(HERE/'CostPilot',self.d/'Parts',self.db)
        self.assertEqual(g['counts'],dict(CANDIDATE=45,NEEDS_SPEC=6,LIFECYCLE_HOLD=2))
        self.assertEqual(len({r['code'] for r in g['rows'] if r['status']=='CANDIDATE'}),22)
        self.assertEqual(len(g['register']['registered']),0)
        for full in (False,True):
            if full:self.complete()
            a=self.process()
            a['greenhouse']=g
            g['rows'][0]['note']='<script>alert(1)</script>'
            html=p.render(a)
            HTMLParser().feed(html)
            self.assertNotIn('<script>',html)
            self.assertIn('&lt;script&gt;',html)
            self.assertEqual(html.count('href="https://item.szlcsc.com/'),55)
            self.assertEqual('¥27.00' in html,full)
        self.db['C116693']['value']='5.1k'
        with self.assertRaises(ValueError):p.greenhouse(HERE/'CostPilot',self.d/'Parts',self.db)

if __name__=='__main__':unittest.main()
