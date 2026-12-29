"""Exercise packaged code only. No model, native editor, browser, or network required."""
from pathlib import Path
import base64, copy, io, json, sys, unittest, zipfile
ROOT=Path(sys.argv.pop(1)).resolve()
sys.path[:0]=[str(ROOT/'brain'),str(ROOT)]
import intake, serve_studio, sheet_native as sn

def demo(name='greenhouse'):
    return json.loads((ROOT/'demos'/(name+'.design.json')).read_bytes())

def request(op='schematic',ok=True,**kw):
    body=json.dumps(dict(op=op,**kw),ensure_ascii=False).encode()
    handler=object.__new__(serve_studio.Handler)
    handler.headers={'Host':'127.0.0.1:8011','Origin':'http://127.0.0.1:8011',
                     'Content-Type':'application/json','X-CostPilot':'s9','Content-Length':str(len(body))}
    handler.path='/api/intake'
    handler.rfile=io.BytesIO(body)
    reply=[]
    handler.send=lambda *a:reply.append(a)
    handler.do_POST()
    assert reply[0][0]==200
    res=json.loads(reply[0][1])
    assert res['release'] is False and res['status']==('OK' if ok else 'BLOCKED'),str(res)[:250]
    if not ok:assert 'archive' not in res and 'sheet' not in res
    return res

def plan(*history,d=None):
    return request('plan',design=d or demo(),history=list(history))['plan']

def customer(text):
    return request('confirm',project=dict(name='测试工程',docs=[],note=text,answers={},ack=True))['file']

def corrupt(archive,a,b):
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(archive))) as src,zipfile.ZipFile(out,'w',8) as target:
        for n in src.namelist():
            data=src.read(n)
            if n.endswith('.epru'):
                assert a in data
                data=data.replace(a,b,1)
            target.writestr(n,data)
    return base64.b64encode(out.getvalue()).decode()

class Tests(unittest.TestCase):
    def test_complete(self):
        q=plan()
        r=request(saved=q)
        s=r['sheet']
        self.assertEqual((len(s['parts']),len(s['nets']),s['pins']),(25,15,73))
        self.assertEqual(s['nets']['SDA'],['U1.4','R1.2','U3.4','J3.4'])
        self.assertEqual(s['nets']['SCL'],['U1.5','R2.2','U3.3','J3.3'])
        self.assertEqual(set(s['nets']['VBUS']),{'J1.A9','J1.B9','F1.1'})
        self.assertEqual(s['nets']['LX'],['U2.7','L1.1'])
        self.assertEqual(s['nets']['CC1'],['J1.A5','R7.1'])
        self.assertFalse(s['release'] or s['approvedForFabrication'] or s['readyForAutomaticRouting'])
        self.assertEqual(s['nativeERC'],'NOT_RUN')
        self.assertEqual(request(saved=q,archive=r['archive'])['checked']['sha256'],s['sha256'])
        self.assertEqual(r,request(saved=q))
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(r['archive']))) as z:
            self.assertEqual(len(z.namelist()),2)
            data=z.read(s['filename'][:-6]+'.epru')
            for token in [b'ATTINY',b'Stage7',b'"docType":"PCB"',b'03_BOM',b'led.epro2',q['design']['name'].encode()]:
                self.assertNotIn(token,data)
    def test_muse_case(self):
        q=plan('数量改为 200 套，增加蜂鸣器，切换到低成本方案',{'sku':'AHT20','fen':425})
        self.assertEqual(q['alternatives'][0]['batch'],611200)
        s=request(saved=q)['sheet']
        self.assertEqual((len(s['parts']),len(s['nets']),s['pins']),(28,16,79))
        self.assertEqual(s['nets']['BEEP'],['U1.18','R11.1'])
        self.assertEqual(s['nets']['LX'],['U2.3','L1.1'])
        self.assertNotIn('FUSED',s['nets'])
    def test_change_reopen_undo(self):
        old=request(saved=plan())
        q=plan('SDA 改到 GPIO6')
        new=request(saved=q)
        self.assertIn('U1.6',new['sheet']['nets']['SDA'])
        self.assertNotIn('U1.4',new['sheet']['nets']['SDA'])
        self.assertNotEqual(old['archive'],new['archive'])
        request(saved=q,archive=old['archive'],ok=False)
        self.assertEqual(old,request(saved=plan()))
    def test_blocked(self):
        for q in [plan('SDA 改到 GPIO5'),plan('高可靠性优先'),plan(d=demo('robot'))]:
            request(saved=q,ok=False)
        f=ROOT/'water/01_水质需求.md'
        w=intake.confirm(dict(name='水质',note='',answers={},ack=True,docs=[intake.extract(f.name,f.read_bytes())]))
        res=request(saved=plan(d=w),ok=False)
        self.assertIn('ZQ-UNK-9000',res['reason'])
    def test_no_trust_cached_fields(self):
        for field in ['digest','state','release','alternatives']:
            q=plan()
            q[field]=True
            request(saved=q,ok=False)
    def test_unwired(self):
        q=plan()
        r=request(saved=q)
        bad=corrupt(r['archive'],b'"startX":',b'"startX":-1111,"ignored":')
        request(saved=q,archive=bad,ok=False)
        bad=corrupt(r['archive'],b'"key":"NET","value":"GND"',b'"key":"NET","value":"VIN"')
        request(saved=q,archive=bad,ok=False)
        for archive in ['','bad','Zm9v']:
            request(saved=q,archive=archive,ok=False)
    def test_fresh_customer(self):
        d=customer('设计总线采集板，主控 ESP32-S3，电源输入 5V，SPI，接口 UART，板框 50×35 mm，100 套')
        s=request(saved=plan('低成本',d=d))['sheet']
        self.assertEqual(s['nets']['MOSI'],['U1.19','J6.3'])
        self.assertEqual(s['nets']['TX'],['U1.10','J5.1'])
        self.assertNotIn('SCL',s['nets'])
    def test_external_rail(self):
        d=customer('设计指示板，主控 ESP32-S3，电源输入 3.3V，接口 LED，按键，板框 50×35 mm，100 套')
        request(saved=plan(d=d),ok=False)
        s=request(saved=plan('低成本',d=d))['sheet']
        self.assertEqual(s['nets']['KEY'],['U1.17','R10.2','SW3.1'])
        self.assertNotIn('LX',s['nets'])
        self.assertNotIn('VIN',s['nets'])
    def test_all_gpio_and_layout(self):
        for gpio,num in [(4,4),(6,6),(9,17),(12,20),(16,9),(21,23)]:
            s=request(saved=plan('SDA 改到 GPIO'+str(gpio)))['sheet']
            self.assertIn('U1.'+str(num),s['nets']['SDA'])
            last={}
            for part in s['parts']:
                x,y,h=part['x'],part['y'],part['h']
                self.assertGreater(y-h-20,last.get(x,85))
                last[x]=y+h+20
                self.assertLess(last[x],s['canvas']['height'])
                self.assertTrue(150<=x<=s['canvas']['width']-150)
    def test_binding(self):
        for history,count,open_count in [([],118,34),(['低成本','增加蜂鸣器'],122,32)]:
            r=request(saved=plan(*history))
            s=r['sheet']
            self.assertEqual(sum(p['landCount'] for p in s['parts']),count)
            doc=sn.c.bridge.docs(io.BytesIO(base64.b64decode(r['archive'])))
            page=sn.c.page(doc)
            nos=[]
            for i,component in sn.items(page,'COMPONENT'):
                fields=sn.c.children(page,i)
                dev=sn.items(doc['DEVICE',fields['Device']],'META')[0][1]['attributes']
                self.assertEqual(fields['Footprint'],dev['Footprint'])
                fp=doc['FOOTPRINT',fields['Footprint']]
                pads=[v['num'] for _,v in sn.items(fp,'PAD')]
                sym=doc['SYMBOL',fields['Symbol']]
                defs=[sn.c.children(sym,pid) for pid,_ in sn.items(sym,'PIN')]
                self.assertEqual(set(pads),{a['Pin Number'] for a in defs})
                for a in defs:
                    if a.get('NO_CONNECT')=='yes':
                        nos.append(fields['Designator']+'.'+a['Pin Number'])
                if fields['Designator']=='U1':self.assertEqual(pads.count('41'),9)
                if fields['Designator']=='J1':
                    self.assertEqual(pads.count('SH'),4)
                    self.assertEqual(set(pads),{'A12','B12','A5','B5','A9','B9','SH'})
            self.assertEqual(len(nos),open_count)
            self.assertTrue(set(nos).isdisjoint(sum(s['nets'].values(),[])))
            self.assertTrue({'J1.A12','J1.B12','J1.SH'}<=set(s['nets']['GND']))
            self.assertEqual(s['nets']['CC2'],['J1.B5','R8.1'])
    def test_wrong_package_link(self):
        q=plan()
        data=request(saved=q)['archive']
        broken=corrupt(data,b'"key":"Footprint","value":"',b'"key":"Footprint","value":"invalid')
        request(saved=q,archive=broken,ok=False)
    def test_pad_drift(self):
        q=plan()
        data=request(saved=q)['archive']
        for a,b in [(b'"num":"SH"',b'"num":"X"'),(b'"centerX":',b'"centerX":12345,"unused":')]:
            request(saved=q,archive=corrupt(data,a,b),ok=False)
    def test_nc_drift(self):
        q=plan()
        data=request(saved=q)['archive']
        request(saved=q,archive=corrupt(data,b'"key":"NO_CONNECT","value":"yes"',
                                        b'"key":"NO_CONNECT","value":"no"'),ok=False)
        bad=copy.deepcopy(request(saved=q)['sheet']['parts'])
        p=next(a for a in bad if a['ref']=='U3')
        p['pins'][2]['net']=''
        with self.assertRaises(ValueError):sn.pkg.prepare(bad)

    def test_nondefault_ref(self):
        d=demo()
        d['bom'][1]['ref']='R7'
        s=request(saved=plan(d=d))['sheet']
        self.assertIn('R7.2',s['nets']['SDA'])
        self.assertNotIn('R7.1',s['nets']['CC1'])
        d['bom'][1]['ref']='R2'
        request(saved=plan(d=d),ok=False)

if __name__=='__main__':unittest.main()
