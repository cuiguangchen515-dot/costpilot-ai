"""Run with the unpacked app path as the first argument. No live calls."""
from pathlib import Path
import sys, unittest, json, copy, io
ROOT=Path(sys.argv.pop(1)).resolve()
sys.path[:0]=[str(ROOT/'brain'),str(ROOT)]
import intake,serve_studio


def demo(k='greenhouse'):
    return json.loads((ROOT/'demos'/(k+'.design.json')).read_bytes())


def request(ok=True,**kw):
    body=json.dumps(dict(op='plan',**kw),ensure_ascii=False).encode()
    result=intake.handle(body)
    assert result['release'] is False
    if ok:
        assert result['status']=='OK',result.get('reason')
        return result['plan']
    assert result['status']=='BLOCKED',str(result)[:120]


def plan(edit=None,k='greenhouse'):
    return request(design=demo(k),**({} if edit is None else {'edit':edit}))


def choice(p):
    return p['alternatives'][p['state']['tier']]


class PlannerTests(unittest.TestCase):
    def test_greenhouse(self):
        p=plan()
        self.assertEqual(p['quoteStatus'],'INCOMPLETE')
        self.assertEqual(len(p['alternatives']),3)
        self.assertEqual([x['estimate'] for x in p['alternatives']],[2896,3411,4126])
        for x in p['alternatives']:
            self.assertEqual(x['batch'],100*x['estimate'])
            self.assertEqual(x['estimate'],sum(i['unitFen']*i['units'] for i in x['lines']))
            self.assertEqual(x['margin'],3500-x['estimate'])
            self.assertEqual(x['state'],'REVIEW')
            self.assertNotIn('LED',x['flags'])
            self.assertIn('OLED',x['flags'])
            self.assertTrue(any(i['model']=='AHT20' for i in x['lines']))
            self.assertEqual(sum(len(i.get('source',[])) for i in x['lines']),3)
            self.assertEqual({i['pin'] for i in x['pins']},{'GPIO4','GPIO5'})

    def test_robot(self):
        for x in plan(k='robot')['alternatives']:
            self.assertEqual(x['state'],'BLOCKED')
            self.assertEqual(x['missing'],1)
            self.assertIsNone(x['margin'])
            self.assertEqual(next(i['units'] for i in x['lines'] if i['model']=='DRV8874'),2)
            pins={i['signal']:i['pin'] for i in x['pins']}
            self.assertEqual([pins['ENC_A'],pins['ENC_B']],['PA0','PA1'])
            for token in ['单路编码器','连续','U2']:
                self.assertIn(token,str(x['issues']))

    def test_reprice(self):
        p=plan('数量改为 200 套，增加蜂鸣器，切换到低成本方案')
        self.assertEqual(p['state']['tier'],0)
        self.assertEqual(choice(p)['batch'],601200)
        self.assertEqual(choice(p)['estimate'],3006)
        self.assertIn('蜂鸣器',choice(p)['groups'])
        self.assertEqual(p['design'],demo())
        x=choice(plan('单板预算改为 30 元'))
        self.assertEqual(x['margin'],-411)
        x=choice(plan('整批预算改为 3500 元'))
        self.assertEqual(x['margin'],8900)

    def test_prices(self):
        p=plan(dict(sku='AHT20',fen=425))
        for a,b in zip(p['alternatives'],plan()['alternatives']):
            self.assertEqual(a['estimate']-b['estimate'],50)
        self.assertEqual(p['quoteStatus'],'INCOMPLETE')
        for item in [dict(sku='AHT20',fen=-1),dict(sku='absent',fen=9),dict(sku='AHT20',fen=True)]:
            request(False,design=demo(),edit=item)

    def test_restore(self):
        p=plan('增加蜂鸣器')
        saved=copy.deepcopy(p)
        saved['alternatives'][1]['estimate']=1
        self.assertEqual(request(saved=saved),p)
        saved['history'][0]='去掉蜂鸣器'
        request(False,saved=saved)
        self.assertEqual(request(design=p['design'],history=p['history'][:-1]),plan())

    def test_bad_inputs(self):
        for patch in [dict(release=True),dict(readyForAutomaticRouting=True),dict(state='DRAFT'),
                      dict(schema='costpilot.intake/1'),dict(bom=[{}]),dict(normalized={})]:
            request(False,design={**demo(),**patch})
        for key,value in [('quantity',0),('quantity',True),('input_V',[12,12]),('board_mm',None)]:
            d=demo()
            d['normalized'][key]=value
            request(False,design=d)
        for edit in ['数量改为0套','预算改成25元','增加LED，任意别的操作','增加LED，降低保险等级','，','切换到超低价']:
            request(False,design=demo(),edit=edit)

    def test_pin_conflict(self):
        x=choice(plan('SDA 改到 GPIO5'))
        self.assertEqual(x['state'],'BLOCKED')
        self.assertIn('同时分给',str(x['issues']))
        x=choice(plan('SDA 改到 GPIO9'))
        self.assertEqual(x['state'],'REVIEW')
        self.assertIn('GPIO9',str(x['wires']))
        self.assertEqual(choice(plan('去掉 I2C'))['state'],'BLOCKED')

    def test_rails(self):
        self.assertIn('USB',str(choice(plan('输入改为 12 V'))['issues']))
        self.assertIn('4.5–37',str(choice(plan('供电改为 48 V','robot'))['issues']))
        self.assertEqual(choice(plan('供电改为 80 V'))['state'],'BLOCKED')
        d=demo()
        d['requirements']['current']='10 mA'
        self.assertIn('不足',str(choice(request(design=d))['issues']))

    def test_origin(self):
        self.assertEqual(choice(plan('仅限国产'))['state'],'BLOCKED')
        self.assertIn('SHT40',str(choice(plan('不限产地'))['lines']))
        self.assertIn('AHT20',str(choice(plan('国产优先'))['lines']))

    def test_third_design(self):
        proj=dict(name='通信节点',note='设计总线采集板，主控允许选型，电源输入 12V，RS485，SPI，接口 UART，板框 50×35mm，80套。',docs=[],answers={},ack=True)
        d=intake.confirm(proj)
        p=request(design=d)
        x=choice(p)
        self.assertIn('THVD1450',str(x['lines']))
        self.assertIn('SPI',x['groups'])
        self.assertIn('UART',x['groups'])
        self.assertNotIn('OLED',x['flags'])
        self.assertEqual(x['state'],'REVIEW')
        d['requirements']['controller']='未建模芯片'
        self.assertEqual(choice(request(design=d))['state'],'BLOCKED')

    def test_change_of_scope(self):
        p=plan('把数量改成200，去掉显示屏，增加LED')
        self.assertEqual(p['state']['qty'],200)
        self.assertNotIn('OLED',choice(p)['flags'])
        self.assertIn('LED',choice(p)['flags'])
        self.assertEqual(choice(p)['state'],'BLOCKED')
        self.assertIn('替代提示',str(choice(p)['issues']))

    def test_browser_numbers(self):
        p=plan('输入改为 5 V')
        browser=json.loads(json.dumps(p),parse_float=lambda x:int(float(x)) if float(x).is_integer() else float(x))
        self.assertEqual(request(saved=browser),p)
        self.assertEqual(p['alternatives'],plan()['alternatives'])
        self.assertEqual(choice(request(design=browser['design']))['lines'],choice(p)['lines'])

    def water_input(self):
        f=ROOT/'water/01_水质需求.md'
        doc=intake.extract(f.name,f.read_bytes())
        return intake.confirm(dict(name='水质监测板',docs=[doc],note='',answers={},ack=True))

    def test_water_input(self):
        d=self.water_input()
        self.assertIn('浊度传感器 ZQ-UNK-9000',d['requirements']['interfaces'])
        p=request(design=d)
        for x in p['alternatives']:
            self.assertEqual(x['state'],'BLOCKED')
            self.assertEqual(x['missing'],2)
            self.assertIsNone(x['margin'])
            self.assertFalse(x['pins'])
            part,=[row for row in x['lines'] if row['model']=='ZQ-UNK-9000']
            self.assertEqual(part['units'],0)
            self.assertIsNone(part['unitFen'])
            self.assertIsNone(part['subtotal'])
            self.assertEqual(part['requestedSensor']['source'],'01_水质需求.md')
            self.assertNotIn('指定传感器',str(x['wires']))
            self.assertTrue(any('ZQ-UNK-9000' in row['text'] and row['level']=='BLOCK' for row in x['issues']))
        self.assertEqual(request(saved=p),p)

    def test_legacy_sensor_evidence(self):
        d=self.water_input()
        d['requirements']['interfaces']='RS485'
        d['evidence']['interfaces']=[h for h in d['evidence']['interfaces'] if h['value']=='RS485']
        legacy=request(design=d)
        self.assertIn('ZQ-UNK-9000',str(choice(legacy)['lines']))
        self.assertEqual(legacy['design'],d)
        d['manualFields']=['interfaces']
        self.assertNotIn('ZQ-UNK-9000',str(choice(request(design=d))['lines']))

    def test_sensor_generic(self):
        for sensor in ['压力传感器型号为 MP-123-X','MP-123-X 水位传感器']:
            d=intake.confirm(dict(name='测试',docs=[],note='功能：液位监测。主控 ESP32-S3，输入 5V，I2C，板框 30x40 mm，50 套。'+sensor,answers={},ack=True))
            x=choice(request(design=d))
            self.assertTrue(any(t['model']=='MP-123-X' for t in x['lines']))
            self.assertEqual(x['state'],'BLOCKED')
            d['bom']=[dict(ref='S1',model='MP-123-X',quantity='2',package='待核')]
            x=choice(request(design=d))
            part,=[row for row in x['lines'] if row['model']=='MP-123-X']
            self.assertEqual(part['units'],2)

    def test_no_misplaced_sensor(self):
        for note in ['不需要压力传感器 MP-123-X','传感器 I2C','传感器 RS485']:
            d=demo()
            d['originalBrief']=note
            self.assertNotIn('指定传感器',choice(request(design=d))['groups'])
        d=demo()
        d['requirements']['interfaces']+='；温湿度传感器 SHT40'
        for x in request(design=d)['alternatives']:
            self.assertEqual([t['model'] for t in x['lines'] if t['group']=='温湿度'],['SHT40'])
            self.assertNotIn('指定传感器',x['groups'])

    def test_route(self):
        body=json.dumps(dict(op='plan',design=demo())).encode()
        h=object.__new__(serve_studio.Handler)
        h.path='/api/intake'
        h.headers={'Host':'127.0.0.1:8228','Origin':'http://127.0.0.1:8228','X-CostPilot':'s9',
                   'Content-Type':'application/json','Content-Length':str(len(body))}
        h.rfile=io.BytesIO(body)
        out=[]
        h.send=lambda code,b=None,mime=None:out.append((code,json.loads(b) if b else None))
        h.do_POST()
        self.assertEqual(out[-1][1]['plan'],plan())
        h.headers['Origin']='https://invalid.example'
        h.do_POST()
        self.assertEqual(out[-1][0],403)


if __name__=='__main__':unittest.main()
