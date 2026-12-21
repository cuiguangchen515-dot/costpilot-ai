import base64,hashlib,json,os,secrets,unittest
from unittest.mock import patch
import providers,studio

FULL='输入3.3V 输出1.8V，32×20mm，LDO，电流30mA'
BASE='LDO，3.3 V 转 1.8 V，板子 32×20 mm，电流还没定。'

class Workbench(unittest.TestCase):
    def setUp(self):
        self.time=0
        self.s=studio.Studio(lambda:self.time)
        self.state=dict(session='',revision=0)
        env=patch.dict(os.environ,{'COSTPILOT_ALLOW_LIVE':'0','COSTPILOT_PRICE_BOOK':''})
        env.start()
        self.addCleanup(env.stop)

    def send(self,op,**kw):
        return self.s.respond(dict(self.state,op=op,**kw))

    def ask(self,text,live=False):
        r=self.send('ask',text=text,confirmed=live,provider='deepseek' if live else 'mock')
        if 'session' in r:self.state={k:r[k] for k in self.state}
        return r

    def test_flow(self):
        self.assertEqual(self.ask(BASE)['missing'],['mA'])
        self.assertEqual(self.send('generate')['reason'],'VALIDATION_REQUIRED')
        self.assertEqual(self.ask('30mA')['evidence']['mA'][0]['turn'],2)
        self.assertEqual(self.send('generate',parameters={})['status'],'BLOCKED')
        r=self.send('generate')
        self.assertEqual(r['nativeDRC'],'NOT_RUN')
        self.assertFalse(r['release'])
        self.assertEqual([t['status'] for t in r['trace']],['VALID','GENERATED'])
        self.assertEqual(r['sha256'],hashlib.sha256(base64.b64decode(r['archive'])).hexdigest())
        self.assertEqual(len(r['geometry']['lines']),r['counts']['tracks'])
        self.assertFalse(self.s.sessions[self.state['session']]['engine'].out.exists())
        self.assertEqual(self.send('generate')['reason'],'ALREADY_GENERATED')

    def test_stale(self):
        self.ask(FULL)
        prior=self.state.copy()
        self.ask('电流改为80mA')
        self.assertEqual(self.s.respond(dict(prior,op='generate'))['reason'],'STALE_REVISION')
        self.assertEqual(self.send('generate')['reason'],'VALIDATION_REQUIRED')

    def test_expire(self):
        self.ask(BASE)
        self.assertEqual(self.send('reset')['status'],'RESET')
        self.assertEqual(self.send('generate')['reason'],'SESSION_EXPIRED')
        self.state=dict(session='',revision=0)
        self.ask(FULL)
        self.time=1801
        self.assertEqual(self.send('quote',count=1)['reason'],'SESSION_EXPIRED')

    def test_quote(self):
        self.ask(FULL)
        for n in [False,0,1.5,10000,'10']:
            self.assertEqual(self.send('quote',count=n)['reason'],'INVALID_COUNT')
        q=self.send('quote',count=3)
        self.assertEqual(q['status'],'QUOTE_INCOMPLETE')
        self.assertEqual(len(q['rows']),3)
        self.assertFalse(q['comparison']['optimizationEligible'])
        self.assertFalse(q['comparison']['allowPurchase'])
        self.assertEqual(self.send('generate')['status'],'GENERATED')

    def test_explicit_demo(self):
        self.ask(FULL)
        d=self.send('demo',count=3)
        self.assertTrue(d['demo'])
        self.assertEqual(d['status'],'ESTIMATED')
        self.assertFalse(d['comparison']['optimizationEligible'])
        self.assertEqual(self.send('quote',count=3)['status'],'QUOTE_INCOMPLETE')

    def test_offline(self):
        with patch.object(studio.DeepSeek,'complete') as f:
            self.assertEqual(self.ask(FULL,True)['reason'],'LIVE_DISABLED')
            f.assert_not_called()

    def test_simulated_transport(self):
        secret=secrets.token_hex(24)
        q=dict(id='LDO',vin=3.3,vout=1.8,mA=30,width=32,height=20)
        with patch.dict(os.environ,dict(DEEPSEEK_API_KEY=secret,DEEPSEEK_MODEL='deepseek-flash',COSTPILOT_ALLOW_LIVE='1')),patch.object(providers,'connect') as fake:
            response=fake.return_value.getresponse.return_value
            response.status=200
            response.read.side_effect=[b'{}',json.dumps(providers.reply('validate',q)).encode()]
            self.assertEqual(self.send('ask',text=FULL,provider='deepseek',confirmed=False)['reason'],'LIVE_DISABLED')
            r=self.ask(FULL,True)
            self.assertEqual(r['status'],'VALID')
            self.assertEqual(len(r['attempts']),2)
            self.assertNotIn(secret,json.dumps(r))
            self.assertEqual(self.ask(FULL)['reason'],'MODE_LOCKED')
            self.assertEqual(self.send('generate')['status'],'GENERATED')
            self.assertEqual(fake.call_count,2)

    def test_proxy(self):
        with patch.dict(os.environ,{'COSTPILOT_TUNNEL_PORT':'8123'}),patch('http.client.HTTPSConnection') as c:
            providers.connect('api.deepseek.com')
            c.return_value.set_tunnel.assert_called_once_with('api.deepseek.com',443)
            self.assertTrue(c.call_args.kwargs['context'].check_hostname)

    def test_bad_input(self):
        for s in ['sk-'+secrets.token_hex(12),'','密码','a'*2001]:
            self.assertEqual(self.ask(s)['reason'],'INPUT_REJECTED')
        self.assertFalse(self.s.sessions)
        for origin in ['https://other.invalid','null','','http://127.0.0.1:8765.other.invalid']:
            self.assertFalse(studio.local({'Host':'127.0.0.1:8765','Origin':origin,'Content-Type':'application/json','X-CostPilot':'s9'}))
        self.assertEqual(studio.handle(b'{"op":"reset","op":"catalog"}')['reason'],'BAD_JSON')
