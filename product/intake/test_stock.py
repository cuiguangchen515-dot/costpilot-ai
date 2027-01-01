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
 def test_placeholder_and_partial_sign(self):
    for name in ['-','待签收','UNKNOWN','N/A','  ','...','12345']:
        self.assertIsNone(s.evaluate(self.form,self.b,self.e,name)['verifiedSavings'])
    self.b['options'][0]['quoteId']='unknown'
    self.assertEqual(self.runbook()['status'],'INCOMPLETE')
    raw=s.de.zip_files(dict(self.e,**{'quotes.json':s.de.pack(self.b)}))
    with self.assertRaises(InputError):
        s.bundle(dict(proof=base64.b64encode(raw).decode(),confirmed=True,reviewHash=s.de.sha(raw),reviewer='UNIT TEST'),self.form)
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
 def test_wait_fit(self):
    self.b['options'][0]['items'][0]['fitChecked']=False
    q=self.runbook()
    self.assertEqual(q['status'],'INCOMPLETE')
    self.assertEqual(q['options'][0]['lines'],[])
    self.assertIsNone(q['verifiedSavings'])
 def test_changed_number_cannot_duplicate_offer(self):
    a,b,c=self.b['options']
    self.b['offers'].pop(b['items'][0]['code'])
    b.update(items=copy.deepcopy(a['items']),total=a['total'],quoteId='OTHER-ID')
    self.assertEqual(self.runbook()['status'],'INCOMPLETE')
 def test_negative_spares(self):
    for n in [-1,True,1.5,None]:
        self.b['offers']['C900']['spares']=n
        with self.assertRaises(InputError):self.runbook()
 def test_copy(self):
    a,b,c=self.b['options']
    for o in (b,c):
        self.b['offers'].pop(o['items'][0]['code'])
        o.update(items=copy.deepcopy(a['items']),total=a['total'])
    self.assertEqual(self.runbook()['status'],'INCOMPLETE')
 def test_reverse_catalog(self):
    a=self.b['options'][0]
    a['items'][0]['code']='C503357'
    with self.assertRaisesRegex(InputError,'已知商城映射'):self.runbook()
 def test_ref_sources(self):
    q=self.runbook()
    for ref,rows in q['byRef'].items():
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[1]['fen']-rows[0]['fen'],q['reconciliation'][ref][0])
        self.assertEqual([r['code'] for r in rows],['C900','C901','C902'])
 def test_domestic_sensor_url(self):
    form=s.template('d',100,[dict(value='AHT20-F',package='GEN_AHT20',ref='U1')])
    for opt in form['options']:
        row=opt['items'][0]
        self.assertEqual((row['code'],row['url'],row['fitChecked']),('C3012622','https://item.szlcsc.com/3517691.html',False))
    wrong=copy.deepcopy(form)
    wrong['options'][1]['items'][0]['url']='https://item.szlcsc.com/999999999999.html'
    with self.assertRaises(InputError):s.evaluate(form,wrong,{},'')
    for opt in wrong['options']:opt['items'][0]['url']='https://item.szlcsc.com/999999999999.html'
    with self.assertRaisesRegex(InputError,'已知商城映射'):s.evaluate(form,wrong,{},'')
 def test_sensor_guard(self):
    def probe(value,mpn,code,url=''):
        form=s.template('d',100,[dict(value=value,package='GEN_AHT20',ref='U1')])
        b=copy.deepcopy(form)
        for opt in b['options']:opt['items'][0].update(mpn=mpn,code=code,url=url,fitChecked=True)
        return s.evaluate(form,b,{},'')
    with self.assertRaisesRegex(InputError,'TVS'):probe('AHT20-F','AHT20-F','C842826')
    with self.assertRaisesRegex(InputError,'C3012622'):probe('AHT20-F','AHT20-F','C11111')
    with self.assertRaisesRegex(InputError,'独立候选板'):probe('AHT20','AHT20-F','C3012622')
    for value,code,url,msg in [('AHT20','C503357','https://item.szlcsc.com/515997.html','停售'),('AHT20-F','C3012622','','国内商品链接')]:
        q=probe(value,value,code,url)
        self.assertIn(msg,str(q['missing']))
        self.assertIsNone(q['verifiedSavings'])
if __name__=='__main__':unittest.main()
