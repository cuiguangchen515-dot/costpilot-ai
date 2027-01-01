"""Only synthetic responses in temporary folders. No writes to the delivered baseline."""
import contextlib, io, csv, json, tempfile, shutil, sys, unittest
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
        self.fees=[[t,'100',self.day,self.day,'是','TEST','TEST','4','10',str(10+i),'0','0',str(27+i),'pcb.csv|smt.csv|charges.csv','TEST-'+str(i)]
                   for i,t in enumerate(p.TIERS)]
        for name in ('stock','pcb','smt'):
            (self.box/'proof'/(name+'.csv')).write_bytes(('SYNTHETIC ONLY '+name+'\n').encode()*6)
        with (self.box/'proof/charges.csv').open('w',encoding='utf8',newline='') as f:
            writer=csv.writer(f)
            writer.writerow(p.desk.s.CHARGE_COLUMNS)
            for i,t in enumerate(p.TIERS):
                writer.writerow([t,'TEST-'+str(i),'TEST','TEST','4','是']+['FIXTURE']*7+[0,0,9+i,1,0,0])
    def test_charge_split_and_terms(self):
        self.complete()
        fp=self.box/'proof/charges.csv'
        original=list(csv.reader(io.StringIO(fp.read_text('utf8'))))
        for idx,v in [(1,'wrong'),(5,'否'),(7,'changed'),(12,''),(14,'0.01'),(16,'0.99'),(17,'-1')]:
            data=[r[:] for r in original]
            data[2][idx]=v
            with fp.open('w',encoding='utf8',newline='') as f:csv.writer(f).writerows(data)
            q=self.process()['quote']
            self.assertEqual(q['status'],'INCOMPLETE')
            self.assertIsNone(q['verifiedSavings'])
            self.assertIn('均衡 · 贴装明细',q['missing'][0])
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
    def test_itemized_discrepancies(self):
        self.complete()
        self.fees[1][12]='28.01'
        self.fees[1][7]='7'
        self.save('fees',self.fees)
        self.prices[0][6]='1'
        self.save('stock',self.prices)
        q=self.process()['quote']
        self.assertEqual(q['status'],'INCOMPLETE')
        self.assertIsNone(q['verifiedSavings'])
        issues=list(csv.DictReader(io.StringIO(p.desk.unresolved(q).decode('utf-8-sig'))))
        self.assertTrue(any('相差 -1 分' in r['缺项'] and r['位号或字段']=='整批总额' for r in issues))
        self.assertTrue(any(r['位号或字段']=='交期天' for r in issues))
        self.assertTrue(any(r['表单']=='stock.csv' and r['位号或字段']==self.prices[0][0] for r in issues))
    def reviewed(self):
        # Exercise the same two calls as the workbench, only with temporary fixture bytes.
        self.complete()
        folder,status=p.run(self.d,self.runtime)
        self.assertEqual(status,'PENDING_REVIEW')
        form=p.desk.template(self.base)
        body=dict(proof=p.base64.b64encode((folder/'proof.zip').read_bytes()).decode())
        pending=p.desk.s.bundle(body,form)['quote']
        self.assertIsNone(pending['verifiedSavings'])
        body.update(confirmed=True,reviewer='SYNTHETIC FIXTURE',reviewHash=pending['reviewHash'])
        receipt=p.desk.s.bundle(body,form)['quote']
        dest=self.d/'Signed'
        dest.mkdir()
        path=dest/'cost-review.json'
        path.write_bytes(p.desk.pack(receipt))
        return receipt,path
    def test_reconcile_manual_report(self):
        receipt,path=self.reviewed()
        with contextlib.redirect_stdout(io.StringIO()):out,status=p.run(self.d,self.runtime)
        self.assertEqual(status,'REVIEWED')
        review=json.loads((out/'review.json').read_bytes())
        self.assertEqual(review['quote'],receipt)
        self.assertEqual(review['verifiedSavings'],100)
        self.assertFalse(review['release'] or review['approvedForPurchase'] or receipt['supplierAuthenticated'])
        self.assertEqual(json.loads((out/'report.json').read_bytes()),receipt)
        self.assertEqual(len(receipt['byRef']),7)
        self.assertEqual(review['receiptSHA256'],p.desk.s.de.sha(path.read_bytes()))
        self.assertIn('低成本档节省 ¥1.00',(out/'index.html').read_text('utf8'))
        self.assertEqual(p.saving_label(0),'两档同价')
        self.assertIn('多花',p.saving_label(-12))
    def test_reject_tampered_or_expired_review(self):
        receipt,path=self.reviewed()
        for key,value in [('verifiedSavings',101),('verifiedSavings',100.0),('asOf','2000-01-01'),
                          ('reviewHash','0'*64),('reviewer','待签收'),('status','PENDING_REVIEW'),
                          ('release',True),('byRef',{}),('reconciliation',{})]:
            path.write_bytes(p.desk.pack(dict(receipt,**{key:value})))
            with self.assertRaises(ValueError,msg=key):p.run(self.d,self.runtime)
    def test_replaced_original_and_stock_shortage(self):
        receipt,path=self.reviewed()
        proof=self.box/'proof'/'pcb.csv'
        prev=proof.read_bytes()
        proof.write_bytes(prev+b'CHANGED')
        with self.assertRaisesRegex(ValueError,'回执'):p.run(self.d,self.runtime)
        proof.write_bytes(prev)
        self.prices[0][6]='1'
        self.save('stock',self.prices)
        with self.assertRaisesRegex(ValueError,'不完整'):p.run(self.d,self.runtime)
    def test_inbox_does_not_sign(self):
        receipt,path=self.reviewed()
        (self.box/'cost-review.json').write_bytes(path.read_bytes())
        path.unlink()
        out,status=p.run(self.d,self.runtime)
        self.assertEqual(status,'PENDING_REVIEW')
        self.assertIsNone(json.loads((out/'review.json').read_bytes())['verifiedSavings'])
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
