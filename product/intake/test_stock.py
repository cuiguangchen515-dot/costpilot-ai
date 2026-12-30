"""Purely synthetic prices, never supplied as quotes."""
from pathlib import Path
import sys,unittest,copy,base64
sys.path.insert(0,str(Path(sys.argv.pop(1)).resolve()/'brain'))
import stock_quote as s
from intake_files import InputError

class Stock(unittest.TestCase):
 def setUp(self):
    self.form=s.template('digest',3,[dict(ref=r,value='TEST',package='0603') for r in ['R1','R2']])
    self.b=copy.deepcopy(self.form);day=s.today()
    self.e={'test.csv':b'SYNTHETIC TEST ONLY '*5}
    for i,o in enumerate(self.b['options']):
        code='C'+str(900+i);url='https://item.szlcsc.com/'+str(900+i)+'.html'
        for row in o['items']:row.update(code=code,url=url,mpn='UNIT-R470',fitChecked=True)
        self.b['offers'][code]=dict(mpn='UNIT-R470',url=url,date=day,validTo=day,taxIncluded=True,stock=8,
            moq=5,multiple=4,tiers=[[5,'0.50'],[8,'0.0'+str(i+1)+'625']],evidence='test.csv')
        o.update(date=day,validTo=day,taxIncluded=True,days=3,process='test',destination='test',pcb='5',
            assembly='5',freight='0',other='0',total='10.'+str(13+8*i),evidence='test.csv',quoteId='TEST')
 def runbook(self):return s.evaluate(self.form,self.b,self.e,'UNIT TEST')
 def test_no_role_mpn(self):
    for ref,v,pkg in [('J1','HOST','GEN_HDR4'),('C1','100n','GEN_0603'),('U2','AHT20','GEN_SOIC8'),('R9','10k','GEN_0603')]:
        form=s.template('d',1,[dict(ref=ref,value=v,package=pkg)])
        for o in form['options']:
            item=o['items'][0]
            self.assertEqual((item['value'],item['mpn'],item['code'],item['url']),(v,'','',''))
    self.assertTrue(s.mpn_ok('1N4148',item))
 def test_legacy_placeholder_rejected(self):
    for bad in ['HOST','100n','100nF','4.7k','1k','100R','10u','LED-KA','PTC TBD']:
        self.assertFalse(s.mpn_ok(bad,dict(package='0603')))
    for item in self.b['options'][0]['items']:item['mpn']='100n'
    with self.assertRaises(InputError):self.runbook()
 def test_fen(self):
    r=self.runbook()
    self.assertEqual(r['verifiedSavings'],8)
    self.assertEqual(sum(v[0] for v in r['reconciliation'].values()),8)
    self.assertEqual(r['options'][0]['lines'][0]['buy'],8)
    self.assertFalse(r['supplierAuthenticated'])
 def test_transport(self):
    import runpy
    api=runpy.run_path(str(Path(__file__).with_name('lcsc_read.py')))
    def send(headers,req):
        method=req['method']
        if method=='initialize':return 'example-session',dict(id=req['id'],result=dict(protocolVersion=api['VERSION']))
        if method=='notifications/initialized':return None,None
        self.assertEqual(headers['Mcp-Session-Id'],'example-session')
        if method=='tools/list':
            tools=[dict(name=k,inputSchema=dict(properties=dict(code=dict(type='string'))),
                  annotations=dict(readOnlyHint=k!='stock')) for k in ['stock','product_order','product_search']]
            result=dict(tools=tools)
        else:
            self.assertEqual(req['params'],dict(name='product_search',arguments=dict(code='C123')))
            result=dict(content='C123 synthetic response')
        return None,dict(id=req['id'],result=result)
    call,tools=api['connect']('example',send)
    self.assertEqual(list(tools),['product_search'])
    self.assertFalse(api['capture'](call,tools,'product_search','code','C123')['verified'])
    with self.assertRaises(ValueError):api['capture'](call,tools,'product_order','code','C123')
 def test_unsigned(self):
    self.assertIsNone(s.evaluate(self.form,self.b,self.e,'')['verifiedSavings'])
 def test_missing(self):
    self.e.clear();self.assertIsNone(self.runbook()['verifiedSavings'])
 def test_conditions(self):
    for k,v in [('date','2000-01-01'),('taxIncluded',False),('validTo','2020-02-02'),('days',4),('process','other'),('destination','b'),('total','9'),('assembly','0')]:
        o=self.b['options'][1];old=o[k];o[k]=v
        self.assertIsNone(self.runbook()['verifiedSavings'],k);o[k]=old
 def test_out(self):
    self.b['offers']['C901']['stock']=7
    self.assertIsNone(self.runbook()['verifiedSavings'])
 def test_link(self):
    self.b['options'][1]['items'][0]['url']='https://example.org/901.html'
    self.assertIsNone(self.runbook()['verifiedSavings'])
 def test_qty(self):
    self.b['options'][0]['qty']=4
    with self.assertRaises(InputError):self.runbook()
 def test_ref(self):
    self.b['options'][1]['items'][0]['ref']='C1'
    with self.assertRaises(InputError):self.runbook()
 def test_replay(self):
    def proof():return base64.b64encode(s.de.zip_files(dict(self.e,**{'quotes.json':s.de.pack(self.b)}))).decode()
    body=dict(proof=proof())
    q=s.bundle(body,self.form)['quote']
    self.assertEqual(q['status'],'PENDING_REVIEW')
    body.update(reviewer='UNIT TEST',reviewHash=q['reviewHash'],confirmed=True)
    self.assertEqual(s.bundle(body,self.form)['quote']['verifiedSavings'],8)
    self.e['test.csv']+=b'changed';body.update(proof=proof())
    with self.assertRaises(InputError):s.bundle(body,self.form)
if __name__=='__main__':unittest.main()
