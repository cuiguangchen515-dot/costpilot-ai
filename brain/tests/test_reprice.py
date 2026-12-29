import base64, hashlib, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from studio import Studio
import engineering as eng


class RepriceFlow(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'COSTPILOT_ALLOW_LIVE':'0','COSTPILOT_PRICE_BOOK':''})
        env.start()
        self.addCleanup(env.stop)
        self.s=Studio()

    def start(self,case=1):
        demand=json.loads((eng.core.HERE/'demands.json').read_bytes())[case]
        turn=self.s.respond(dict(session='',revision=0,op='ask',confirmed=False,provider='mock',text=demand['text']))
        self.assertEqual(turn['status'],'VALID')
        self.token=turn['session']
        self.base=self.send('generate')
        self.state=self.send('inspect')
        self.assertEqual(self.state['sha256'],self.base['sha256'])

    def send(self,op,**kw):
        return self.s.respond(dict(op=op,session=self.token,revision=1,**kw))

    def apply(self,text='把 R1 改为 68 kΩ'):
        v=self.state['version']
        preview=self.send('preview',text=text,version=v)
        self.assertEqual(preview['status'],'PREVIEW')
        self.state=self.send('apply',ticket=preview['ticket'],version=v)
        self.assertEqual(self.state['status'],'APPLIED')

    def recalc(self,**kw):
        data=dict(count=3,demo=True,version=self.state['version'],sha256=self.state['sha256'])
        data.update(kw)
        r=self.send('reprice',**data)
        self.assertFalse(r['release'])
        if r.get('editQuote'):
            self.assertFalse(r['comparison']['optimizationEligible'])
            self.assertFalse(r['comparison']['allowPurchase'])
            self.assertEqual(r['editQuote']['sha256'],self.state['sha256'])
        return r

    def test_rc_flow(self):
        self.start()
        before=self.send('demo',count=3)
        self.apply()
        first=self.state['archive']
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.epro2'
            f.write_bytes(base64.b64decode(first))
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(),self.state['sha256'])
            # slot cross-checks both sheets, PCB and the linked library record.
            self.assertEqual(eng.slot(eng.core.docs(f),'R1')[0]['Supplier'],'C23231')
        x=self.recalc()
        self.assertEqual(x['editQuote']['currentMetric']['value'],156.034)
        self.assertEqual([r['deltaCNY'] for r in x['rows']],['0.75']*3)
        self.assertEqual(x['rows'][1]['sameBoard']['differenceCNY'],'9.75')
        self.assertEqual(x['rows'][1]['sameBoard']['aCNY'],'12.75')
        self.assertEqual([r['totalCNY'] for r in x['rows']],['6.75','12.75','15.75'])
        self.apply('把 C1 改为 10 nF')
        two=self.recalc()
        self.assertEqual(two['rows'][1]['deltaCNY'],'0.30')
        self.assertEqual(two['editQuote']['currentMetric']['value'],234.051)
        self.state=self.send('undo',version=2)
        self.assertEqual(self.state['archive'],first)
        self.assertEqual(self.recalc()['rows'],x['rows'])
        self.state=self.send('undo',version=3)
        self.assertEqual(self.state['archive'],self.base['archive'])
        restored=self.recalc()
        self.assertEqual(restored['editQuote']['changes'],[])
        self.assertEqual([r['totalCNY'] for r in restored['rows']],[r['totalCNY'] for r in before['rows']])

    def test_placeholder_prices_only_in_demo(self):
        self.start()
        mock=self.send('demo',count=3)
        fake={i['supplier']:['0.01','0.02'] for r in mock['rows'] for i in r['items']}
        fake['C23231']=['0.02','0.03']
        with patch('studio.prices',return_value=dict(prices=fake,source='模拟单价')):
            q=self.send('quote',count=3)
            self.assertEqual(q['status'],'QUOTE_INCOMPLETE')
            self.assertIsNone(q['rows'][1]['totalCNY'])
            self.apply()
            q=self.recalc(demo=False)
            row=q['rows'][1]
            self.assertEqual(row['unboundRefs'],['J1','J2'])
            for key in ('previousCNY','totalCNY','deltaCNY'):self.assertIsNone(row[key])
            for key in ('aCNY','bCNY','differenceCNY'):self.assertIsNone(row['sameBoard'][key])
            self.assertEqual(q['editQuote']['targetHz'],1060)
            self.assertEqual(q['editQuote']['offsetPercent'],-85.28)
            self.assertEqual(self.recalc()['rows'][1]['totalCNY'],'12.75')

    def test_missing_and_stale(self):
        self.start()
        self.apply()
        r=self.recalc(demo=False)
        self.assertEqual(r['status'],'QUOTE_INCOMPLETE')
        self.assertTrue(all(x['deltaCNY'] is None and x['totalCNY'] is None for x in r['rows']))
        for bad in [dict(count=True),dict(count=10000),dict(version=False),dict(demo='True'),
                    dict(sha256=self.base['sha256']),dict(items=[]),dict(version=0)]:
            self.assertEqual(self.recalc(**bad)['status'],'BLOCKED')
        self.assertEqual(self.send('demo',count=3)['reason'],'EDITED_BOM')

    def test_external_book_minimum_fee_and_channels(self):
        self.start()
        self.apply()
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'prices.json'
            def load(book):
                f.write_text(json.dumps(book),encoding='utf8')
                with patch.dict(os.environ,{'COSTPILOT_PRICE_BOOK':str(f)}):
                    return self.recalc(demo=False)
            book=dict(source='fixture',asOf='2026-12-21',prices={'C859094':['0.3000',''],'C6261804':['0.0100','']})
            partial=load(book)['rows'][0]
            self.assertEqual(partial['previousCNY'],'0.93')
            self.assertIsNone(partial['deltaCNY'])
            book['prices']['C23231']=['0.0400','0.0800']
            book['rules']={'C23231':{'A':{'min':'6','pack':'4','fee':'0.10'}}}
            r=load(book)
            self.assertEqual(r['rows'][0]['totalCNY'],'0.27')
            self.assertEqual(r['rows'][0]['deltaCNY'],'-0.66')
            self.assertIsNone(r['rows'][1]['totalCNY'])
            self.assertEqual(r['rows'][0]['lines'][0]['channel'],'B')
            self.assertIsNone(r['rows'][0]['sameBoard']['differenceCNY'])
            self.assertEqual(r['priceAsOf'],book['asOf'])
            del book['prices']['C859094']
            partial=load(book)['rows'][0]
            self.assertIsNone(partial['previousCNY'])
            self.assertIsNone(partial['deltaCNY'])
            self.assertEqual(partial['totalCNY'],'0.27')

    def test_led_and_tampered_history(self):
        self.start(2)
        self.apply('R1 换成 RC0603FR-0710KP')
        self.assertEqual(self.recalc()['editQuote']['currentMetric']['value'],0.13)
        self.s.sessions[self.token]['editor'].plans[0]['target']='mismatch'
        self.assertEqual(self.recalc()['reason'],'EDIT_BOM_MISMATCH')

    def test_reverse_change_and_out_of_scope(self):
        self.start()
        self.apply()
        self.apply('R1 换成 RC0603FR-0710KP')
        q=self.recalc()
        self.assertEqual(q['editQuote']['changes'],[])
        self.assertEqual(q['rows'][1]['deltaCNY'],'0.00')
        self.start(0)
        self.assertEqual(self.recalc()['reason'],'NO_EDIT_PROFILE')