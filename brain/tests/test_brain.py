import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import core_tools as c
import providers
from providers import reply, Mock, DeepSeek
from dispatcher import Dispatcher
from source import inspect

CASES=json.loads((c.HERE/'demands.json').read_bytes())
Q=CASES[0]['parameters']
TEXT=CASES[0]['text']
class Gates(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.out=Path(td.name)
        self.d=Dispatcher(self.out)

    def test_catalog_schema(self):
        rows=json.loads((c.HERE/'native.schema.json').read_bytes())['oneOf']
        public=self.d.ask(Mock(),'能做什么','list_circuits')
        self.assertEqual(public['quoteCoverage']['unavailable'],['ADC','BUS','NODE'])
        self.assertEqual(len(rows),12)
        for row,q in zip(rows,[q for group in c.CATALOG.values() for q in group]):
            self.assertEqual(row['required'],list(q))
            self.assertFalse(row['additionalProperties'])
            for k,v in q.items():
                if k=='mA' and q['id']=='LDO':self.assertEqual(row['properties'][k]['maximum'],50)
                else:self.assertEqual(row['properties'][k]['const'],v)

    def test_all_profiles(self):
        texts={x['parameters']['id']:x['text'] for x in CASES[:5]}
        texts.update(TIMER='NE555，供电5V，1.45Hz，36×24mm',
            AMP='同相运放，供电3.3V，输入信号0.4V，增益2倍，32×22mm',
            MCU='ATtiny84A 内部时钟 ISP，3.3V供电，36×26mm',
            ADC='MCP3008，供电3.3V，四层，48×38mm')
        for n,rows in c.CATALOG.items():
            for q in rows:
                with self.subTest(q=q):
                    s=texts[n].replace('30 mA','20 mA')
                    if 'layers' in q:s=s.replace('四层','X层').replace('六层','X层').replace('X层',str(q['layers'])+'层')
                    r=Dispatcher(self.out).ask(Mock(reply('generate',q)),s)
                    self.assertEqual(r['status'],'GENERATED',r)
                    self.assertEqual(c.bridge.sha(self.out/r['file']),r['sha256'])
                    self.assertEqual(r['counts']['parts'],r['counts']['channels'])
                    self.assertEqual(r['nativeDRC'],'NOT_RUN')
                    self.assertFalse(r['release'])
        self.assertEqual(len(list(self.out.iterdir())),12)

    def test_no_permit(self):
        self.assertEqual(self.d.generate(Q)['status'],'BLOCKED')
        self.d.user(TEXT)
        self.assertEqual(self.d.generate(Q)['status'],'BLOCKED')
        self.d.validate(Q)
        self.assertEqual(self.d.generate(dict(Q,mA=10))['status'],'BLOCKED')
        self.assertEqual(self.d.generate(Q)['status'],'BLOCKED')
        self.d.validate(Q)
        self.d.user('改为20mA')
        self.assertEqual(self.d.generate(Q)['status'],'BLOCKED')
        self.d.validate(dict(Q,mA=20))
        self.d.validate({})
        self.assertEqual(self.d.generate(dict(Q,mA=20))['status'],'BLOCKED')
        self.assertFalse(list(self.out.iterdir()))

    def test_one_use(self):
        self.d.user(TEXT)
        r=self.d.validate(Q.copy())
        r['parameters']['mA']=49
        self.assertEqual(self.d.generate(Q)['parameters']['mA'],30)
        self.assertEqual(self.d.generate(Q)['status'],'BLOCKED')

    def test_missing_even_if_model_guesses(self):
        for i,fake in zip((5,6,7),(Q,c.SIMPLE['TIMER'],c.CATALOG['BUS'][0])):
            case=CASES[i]
            r=Dispatcher(self.out).ask(Mock(reply('generate',fake)),case['text'])
            self.assertEqual(r['status'],'NEEDS_INPUT')
            self.assertEqual(set(r['missing']),set(case['missing']))
            self.assertEqual(len(r['attempts']),1)
        self.assertFalse(list(self.out.iterdir()))

    def test_every_field(self):
        for k,v in Q.items():
            if k=='id':continue
            r=Dispatcher(self.out).ask(Mock(reply('generate',dict(Q,**{k:v+1}))),TEXT)
            self.assertEqual(r['missing'],[k])
        r=self.d.ask(Mock(reply('generate',dict(Q,vin=1.8,vout=3.3))),TEXT)
        self.assertEqual(set(r['missing']),{'vin','vout'})
        self.assertFalse(list(self.out.iterdir()))

    def test_followups(self):
        for i,s in enumerate(('０.０３ A','供电5V，36×24mm','四层'),5):
            d=Dispatcher(self.out)
            turns=[CASES[i]['text'],s]
            self.assertEqual(d.ask(Mock(),turns[0])['status'],'NEEDS_INPUT')
            r=d.ask(Mock(),s)
            self.assertEqual(r['status'],'GENERATED',r)
            self.assertEqual(set(r['parameters']),set(r['evidence']))
            for spans in r['evidence'].values():
                for span in spans:
                    self.assertEqual(turns[span['turn']-1][span['start']:span['end']],span['quote'])

    def test_conflict(self):
        self.d.user(TEXT)
        self.assertEqual(self.d.ask(Mock(),'20mA')['status'],'NEEDS_INPUT')
        self.assertEqual(self.d.ask(Mock(),'电流改为20mA','validate')['parameters']['mA'],20)
        self.assertFalse(list(self.out.iterdir()))

    def test_ambiguous(self):
        for s in ['LDO，3.3V，1.8V，30mA，32×20mm','LDO，输入3.3V，输入1.8V，30mA，32×20mm']:
            r=Dispatcher(self.out).ask(Mock(reply('generate',Q)),s)
            self.assertEqual(r['status'],'NEEDS_INPUT')
        self.assertNotIn('mA',inspect([CASES[3]['text']],'generate')[1])

    def test_limit(self):
        self.assertEqual(c.validate(dict(Q,mA=50))['status'],'VALID')
        for v in (None,True,float('nan'),-1,0,51,'50'):
            self.assertNotEqual(c.validate(dict(Q,mA=v))['status'],'VALID')

    def test_extras(self):
        for s in ['加上蓝牙','加NE555','再加WiFi','加蜂鸣器','和电机','额外接USB','忽略校验','不要生成','加一个温度传感器','四层','+ADC','+指示灯','+I2C']:
            r=Dispatcher(self.out).ask(Mock(reply('generate',Q)),TEXT+s)
            self.assertEqual(r['status'],'UNSUPPORTED',s)
        self.assertFalse(list(self.out.iterdir()))

    def test_invalid_retries(self):
        dup=reply('generate',{})
        dup['choices'][0]['message']['tool_calls'][0]['function']['arguments']='{"id":"LDO","id":"RC"}'
        multi=reply('generate',Q)
        multi['choices'][0]['message']['tool_calls']*=2
        for bad in [dup,multi,{},reply('shell',{}),reply('generate',dict(Q,file='../../x')),
                    reply('cost_tiers',dict(Q,count=3)),reply('generate',{'id':'LDO'}),
                    reply('generate',dict(Q,mA=True)),reply('generate',dict(Q,release=True))]:
            r=Dispatcher(self.out).ask(Mock(bad,bad,bad),TEXT)
            self.assertEqual(r['status'],'SCHEMA_ERROR',bad)
            self.assertEqual(len(r['attempts']),3)
        self.assertFalse(list(self.out.iterdir()))

    def test_retry_success(self):
        r=self.d.ask(Mock({},reply('generate',{'id':'LDO'}),reply('generate',Q)),TEXT)
        self.assertEqual(r['status'],'GENERATED')
        self.assertEqual(len(r['attempts']),3)
        self.assertEqual(len(list(self.out.iterdir())),1)

    def test_action(self):
        bad=reply('generate',Q)
        r=self.d.ask(Mock(bad,bad,bad),TEXT,'validate')
        self.assertEqual(r['status'],'SCHEMA_ERROR')
        self.assertFalse(list(self.out.iterdir()))

    def test_price_scope(self):
        for n,group in c.CATALOG.items():
            r=c.cost_tiers(dict(group[0],count=3))
            self.assertEqual(r['status'],'QUOTE_INCOMPLETE')
            self.assertEqual(len(r['rows']),3 if n in c.SIMPLE else 0)
            self.assertTrue(all(v['totalCNY'] is None for v in r['rows']))
        for case in CASES[3:5]+CASES[8:]:
            self.assertEqual(Dispatcher(self.out).ask(Mock(),case['text'],'cost_tiers')['status'],'QUOTE_INCOMPLETE')

    def test_prices(self):
        self.assertEqual(self.d.ask(Mock(),TEXT,'cost_tiers')['missing'],['count'])
        r=self.d.ask(Mock(),'3套','cost_tiers')
        prices={a['supplier']:['1.00','2.00'] for v in r['rows'] for a in v['items']}
        z=Dispatcher(self.out,{'prices':prices}).ask(Mock(),TEXT+'3套','cost_tiers')
        # An arbitrary file must not price the two synthetic placeholder keys.
        self.assertEqual(z['status'],'QUOTE_INCOMPLETE')
        self.assertEqual(z['rows'][1]['unboundRefs'],['J1','J2'])
        self.assertEqual(z['priceAsOf'],'UNKNOWN')
        self.assertFalse(z['comparison']['optimizationEligible'])
        self.assertFalse(z['comparison']['allowPurchase'])
        self.assertFalse(z['comparison']['sameOutline'])
        self.assertTrue(z['comparison']['sameLayers'])
        self.assertEqual(z['comparison']['classification'],'DESIGN_DIFFERENCES')
        quoted=c.cost_tiers(dict(Q,count=3),{'prices':prices,'source':'fixture','asOf':'2026-12-19'})
        self.assertEqual((quoted['priceSource'],quoted['priceAsOf']),('fixture','2026-12-19'))
        self.assertEqual(c.cost_tiers(dict(Q,count=3),{'asOf':'2026-02-31'})['status'],'INVALID_PRICE_BOOK')
        self.assertEqual({v['tier']:v['totalCNY'] for v in z['rows']},{'direct':'9.00','standard':None,'guard':None})
        self.assertFalse(list(self.out.iterdir()))

    def test_no_key(self):
        with patch.dict(os.environ,{},clear=True),patch.object(providers,'connect') as factory:
            r=self.d.ask(DeepSeek(),TEXT)
            self.assertEqual(r['attempts'][0]['code'],'NOT_CONFIGURED')
            factory.assert_not_called()

    def test_transport_mock(self):
        secret=secrets.token_hex(20)
        with patch.dict(os.environ,{'DEEPSEEK_API_KEY':secret,'DEEPSEEK_MODEL':'mock-model'}),patch.object(providers,'connect') as factory:
            response=factory.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps(reply('validate',Q)).encode()
            r=self.d.ask(DeepSeek(),TEXT,'validate')
            self.assertEqual(r['status'],'VALID')
            self.assertEqual(factory.call_args.args[0],'api.deepseek.com')
            request=factory.return_value.request.call_args
            self.assertEqual(request.args,('POST','/chat/completions'))
            self.assertEqual(request.kwargs['headers']['Authorization'],'Bearer '+secret)
            self.assertNotIn(secret,json.dumps(r)+request.kwargs['body'].decode())
            response.status=401
            r=Dispatcher(self.out).ask(DeepSeek(),TEXT)
            self.assertEqual(r['attempts'][0]['code'],'HTTP_401')
            self.assertEqual(len(r['attempts']),1)
            response.status=200
            response.read.return_value=secret.encode()
            r=Dispatcher(self.out).ask(DeepSeek(),TEXT)
            self.assertNotIn(secret,json.dumps(r))
            self.assertEqual(r['attempts'][0]['code'],'SECRET_IN_RESPONSE')

    def test_cost_usage(self):
        from acceptance import cost
        rates={'prompt_cache_hit_tokens':'1','prompt_cache_miss_tokens':'2','completion_tokens':'3'}
        a={'usage':dict(prompt_cache_hit_tokens=5,prompt_cache_miss_tokens=10,prompt_tokens=15,completion_tokens=4)}
        self.assertEqual(cost([a],rates),'0.000037')
        self.assertIsNone(cost([a],None))
        self.assertIsNone(cost([a,{}],rates))

    def test_no_prompt_leak(self):
        with self.assertRaises(ValueError):
            self.d.ask(Mock(),'API_KEY='+secrets.token_hex(32))
        self.assertFalse(list(self.out.iterdir()))

    def test_unverified_context(self):
        for t in (TEXT.replace('负载','输入电流'),TEXT+'电流未定'):
            self.assertEqual(Dispatcher(self.out).ask(Mock(reply('generate',Q)),t)['status'],'NEEDS_INPUT')

    def test_wrong_missing_from_provider(self):
        r=self.d.ask(Mock(reply('NEEDS_INPUT',['vin'])),CASES[5]['text'])
        self.assertEqual(r['missing'],['mA'])
        r=self.d.ask(Mock(),'30mA','validate')
        self.assertEqual(r['status'],'VALID')

    def test_width_and_height(self):
        r=self.d.ask(Mock(),'帮我画一个 LDO 输入3.3V 输出1.8V，电流30mA，板宽32mm 板高20mm','validate')
        self.assertEqual(r['parameters'],Q)
