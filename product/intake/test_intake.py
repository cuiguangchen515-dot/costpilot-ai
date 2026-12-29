"""Run on an unpacked Windows preview. Uses only stdlib and the delivered package."""
import base64, io, json, sys, unittest, zipfile
from pathlib import Path

ROOT=Path(sys.argv.pop(1)).resolve()
sys.path[:0]=[str(ROOT/'brain'),str(ROOT)]
import intake, start, serve_studio


def call(op,ok=True,**kw):
    result=intake.handle(json.dumps(dict(op=op,**kw),ensure_ascii=False).encode())
    assert result['status']==('OK' if ok else 'BLOCKED') and result['release'] is False, str(result)[:300]
    return result


def data(name,b):
    return dict(name=name,data=base64.b64encode(b).decode())


def doc(name,b):
    return call('read',**data(name,b))['doc']


def examples():
    return [doc(f.name,f.read_bytes()) for f in sorted((ROOT/'examples').iterdir())]


def project():
    return dict(name='客户测试',note='设计记录仪，主控 STM32F103C8T6，输入 3.3-5V，接口 SPI，尺寸 4×3cm，75 套。',docs=[],answers={},ack=True)


class TestIntake(unittest.TestCase):
    def test_full(self):
        p=dict(name='客户 A',note='',docs=examples(),answers={},ack=True)
        f=ROOT/'samples/led.epro2'
        blob=f.read_bytes()
        p['docs'].append(doc(f.name,blob))
        r=call('review',project=p)['review']
        self.assertEqual(set(r['questions']),{'input','board'})
        self.assertEqual(len(r['evidence']['input']),2)
        self.assertEqual({x['value'] for x in r['evidence']['input']},{'5 V','12 V'})
        self.assertEqual(r['values']['budget'],'35 CNY / 块')
        self.assertEqual(r['values']['layers'],'2 层')
        self.assertEqual(len(r['parts']),3)
        self.assertGreaterEqual(len(r['limits']),2)
        self.assertIn('GPIO4 → SDA',r['values']['pins'])
        call('confirm',False,project=p)
        p.update(answers=dict(input='5 V',board='50×40 mm'))
        packed=call('save',project=p)['file']
        opened=call('open',file=packed)['project']
        self.assertEqual(opened,{**p,'ack':False})
        call('confirm',False,project=opened)
        opened['ack']=True
        payload=call('confirm',project=opened)['file']
        self.assertEqual(payload['normalized']['quantity'],100)
        self.assertEqual(payload['normalized']['input_V'],[5,5])
        self.assertEqual(payload['normalized']['board_mm']['width'],50)
        self.assertEqual(len(payload['sources']),5)
        rows=payload['existingBoards'][0]['records']
        self.assertIn('11 件 · 28 脚 · 9 网',rows[0][1])
        self.assertIn('LED_IO',str(rows))
        self.assertFalse(any(payload[k] for k in ['approvedForFabrication','release','readyForAutomaticRouting']))
        self.assertEqual(f.read_bytes(),blob)
        packed['project']['name']='changed'
        call('open',False,file=packed)

    def test_units_and_scopes(self):
        p=project()
        p['note']+='安装孔距 5×8 mm，禁止使用蓝牙，输入电流 500 mA。'
        r=call('confirm',project=p)['file']
        self.assertEqual(r['normalized']['input_V'],[3.3,5])
        self.assertEqual(r['normalized']['board_mm'],dict(width=40,height=30,upperBound=False))
        self.assertEqual(r['requirements']['current'],'0.5 A')
        self.assertNotIn('蓝牙',r['requirements']['interfaces'])
        self.assertIn('蓝牙',r['requirements']['extra'])
        p['note']='制作采样板。主控 RP2040，供电 3300mV，SPI。板框最大 50mm×4cm。100套，整批预算 900 元。'
        r=call('confirm',project=p)['file']
        self.assertEqual(r['normalized']['board_mm'],dict(width=50,height=40,upperBound=True))
        self.assertEqual(r['requirements']['budget'],'900 CNY / 批')
        self.assertEqual(r['normalized']['input_V'],[3.3,3.3])

    def test_missing_and_bad_values(self):
        p=project()
        self.assertEqual(set(call('review',project=dict(p,note=''))['review']['questions']),intake.REQUIRED)
        for field,value in [('board','0x3 mm'),('input','12-5 V'),('input','0V'),('quantity','0'),
                            ('quantity','1.5'),('quantity','-1'),('controller','待定'),('layers','0'),
                            ('budget','30 元'),('budget','单板便宜')]:
            with self.subTest(item=field,value=value):
                call('confirm',False,project=dict(p,answers={field:value}))
        call('confirm',False,project=dict(p,ack=False))
        call('confirm',False,project=dict(p,name='  '))
        call('confirm',False,project=dict(p,answers={'unknown':'x'}))

    def test_materials_pins(self):
        p=project()
        p['docs']=[doc('parts.csv','位号,型号,数量\nR2,1k,1\nR2,10k,1'.encode('gb18030'))]
        p['note']+='指定 PA2 接 TX，另需 PA2 接 ADC。'
        self.assertEqual(set(call('review',project=p)['review']['questions']),{'materials','pins'})
        call('confirm',False,project=p)
        p['answers']=dict(pins='PA2 接 TX',materials='R2 选 10k')
        call('confirm',project=p)

    def test_handbook_and_drawing(self):
        p=project()
        h=doc('datasheet.md','供电 24V，主控 CH32V003J4M6，VDD 3.6 V'.encode())
        drawing=doc('图纸.txt',b'U1 GND CH32V003J4M6')
        drawing['role']='图纸'
        p['docs']=[h,drawing]
        r=call('review',project=p)['review']
        self.assertTrue(r['needsDrawing'])
        self.assertIn('U1',r['drawing'][0]['labels'])
        self.assertEqual(r['values']['controller'],'STM32F103C8T6')
        call('confirm',False,project=p)
        drawing['annotation']='GPIO4 接 SDA'
        r=call('confirm',project=p)['file']
        self.assertIn('SDA',r['requirements']['pins'])
        h['role']='仅存档'
        self.assertFalse(call('confirm',project=p)['file']['referenceLimits'])

    def test_invalid(self):
        for name,b in [('a.xls',b'not readable'),('a.xlsx',b'bad'),('bad.jpg',b'bad'),('bad.epro2',b'bad'),
                       ('x.docx',b'bad'),('x.txt',b''),('a.pdf',b'not a pdf'),('../x.md',b'x')]:
            call('read',False,**data(name,b))
        p=project()
        a=doc('材料.md',b'notes')
        for docs in [[a,a],[a]*21,[dict(a,role='INVALID')],[dict(a,sha='x')]]:
            call('save',False,project=dict(p,docs=docs))
        for bad in [b'{}',b'{"op":"save","op":"config"}',b'NaN',b'\xff']:
            self.assertEqual(intake.handle(bad)['status'],'BLOCKED')

    def test_office(self):
        def zipdata(files):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                for k,v in files.items():z.writestr(k,v.encode())
            return buf.getvalue()
        w=doc('需求.docx',zipdata({'word/document.xml':'<w:d xmlns:w="urn:w"><w:p><w:t>设计采集板</w:t></w:p></w:d>'}))
        self.assertEqual(w['rows'][0][1],'设计采集板')
        x=doc('BOM.xlsx',zipdata({'xl/workbook.xml':'<doc xmlns:r="urn:r"><sheet name="清单" r:id="a"/></doc>',
            'xl/_rels/workbook.xml.rels':'<Relationships><Relationship Id="a" Target="worksheets/sheet1.xml"/></Relationships>',
            'xl/worksheets/sheet1.xml':'<doc><row r="1"><c r="A1"><v>位号</v></c><c r="C1"><v>型号</v></c></row><row r="2"><c r="A2"><v>R1</v></c><c r="C2"><v>10k</v></c></row></doc>'}))
        parts=call('review',project=dict(project(),docs=[x]))['review']['parts']
        self.assertEqual(parts[0]['model'],'10k')

    def test_structured_word(self):
        buf=io.BytesIO()
        lines=[('功能','测量'),('主控','RP2040'),('数量','30'),('输入','5 V'),('接口','SPI'),('尺寸','3×4cm')]
        table=''.join('<w:tr>'+''.join('<w:tc><w:p><w:t>'+v+'</w:t></w:p></w:tc>' for v in row)+'</w:tr>' for row in lines)
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('word/document.xml',('<w:d xmlns:w="urn:w">'+table+'</w:d>').encode())
        w=doc('设计表.docx',buf.getvalue())
        p=dict(project(),note='',docs=[w])
        self.assertEqual(call('confirm',project=p)['file']['normalized']['quantity'],30)

    def test_ai_isolated(self):
        call('assist',False,text='test',consent=True)
        self.assertFalse(call('config')['ai'])
        class Model:
            def complete_tools(self,text,instruction,tools):
                items=[dict(field='input',value='5 V',quote='输入5V'),
                       dict(field='board',value='100x20 mm',quote='不存在')]
                return {'choices':[{'message':{'tool_calls':[{'function':{'name':'propose','arguments':json.dumps(dict(items=items))}}]}}]}
        intake.AI_ENABLED=True
        try:
            for text,consent in [('输入5V',False),('sk-'+'a'*20,True),('A'*8001,True)]:
                with self.assertRaises(intake.InputError):
                    intake.assist(text,consent,Model())
            self.assertEqual(len(intake.assist('输入5V',True,Model())['proposals']),1)
        finally:intake.AI_ENABLED=False

    def test_robot_intake(self):
        docs=[doc(f.name,f.read_bytes()) for f in sorted((ROOT/'replay').iterdir())]
        p=dict(project(),note='',docs=docs)
        r=call('review',project=p)['review']
        self.assertEqual(set(r['questions']),{'input'})
        self.assertEqual({x['value'] for x in r['evidence']['input']},{'12 V','24 V'})
        self.assertTrue(any('U2' in warning and '数量为 2' in warning for warning in r['notices']))
        self.assertEqual(r['parts'][1]['quantity'],'2')
        call('confirm',False,project=p)
        p['answers']['input']='24 V'
        pack=call('save',project=p)['file']
        reopened=call('open',file=pack)['project']
        self.assertFalse(reopened['ack'])
        reopened['ack']=True
        final=call('confirm',project=reopened)['file']
        self.assertEqual(final['normalized']['input_V'],[24,24])
        v=final['requirements']
        self.assertEqual(v['controller'],'STM32G474')
        self.assertEqual(v['current'],'峰值 3 A')
        self.assertEqual(v['pins'],'PA0 → 编码器 A 相；PA1 → 编码器 B 相')
        self.assertEqual(v['interfaces'],'CAN；编码器；电机驱动接口')
        self.assertEqual(v['placement'],'电机驱动接口靠下侧；安装孔 M3 四角')
        self.assertEqual(v['budget'],'180 CNY / 块')
        self.assertEqual(v['quantity'],'20')
        self.assertEqual(v['layers'],'4 层')
        self.assertEqual(v['board'],'80 × 60 mm')
        self.assertEqual(len(final['evidence']['pins']),2)

    def test_distinct_phases(self):
        p=project()
        p['note']+='PA0 接编码器 A 相，PA0 接编码器A相。'
        self.assertEqual(call('confirm',project=p)['file']['requirements']['pins'],'PA0 → 编码器 A 相')
        p['note']+='PA0 接编码器 B 相。'
        self.assertIn('pins',call('review',project=p)['review']['questions'])
        call('confirm',False,project=p)
        p['answers']['pins']='PA0 → 编码器 B 相'
        self.assertEqual(call('confirm',project=p)['file']['requirements']['pins'],p['answers']['pins'])

    def test_phase_and_position_variants(self):
        for label in ['编码器 Z 相','编码器 A+','编码器B-','encoder A','编码器A通道']:
            p=project()
            p['note']+='GPIO4 接'+label+'，接口在上侧。峰值电流 350 mA。'
            r=call('confirm',project=p)['file']['requirements']
            self.assertEqual(r['pins'],'GPIO4 → '+label)
            self.assertEqual(r['placement'],'接口在上侧')
            self.assertEqual(r['current'],'峰值 0.35 A')
        p=project()
        p['note']+='峰值电流 3 A，持续电流 1 A。'
        self.assertIn('current',call('review',project=p)['review']['questions'])
        p['answers']['current']='峰值 3 A，持续 1 A'
        self.assertEqual(call('confirm',project=p)['file']['requirements']['current'],'峰值 3 A,持续 1 A')

    def test_http_contract(self):
        # Run real POST routing without binding a port or using the network.
        def req(body,origin='http://127.0.0.1:8181'):
            b=json.dumps(body).encode()
            handler=object.__new__(serve_studio.Handler)
            handler.path='/api/intake'
            handler.rfile=io.BytesIO(b)
            handler.headers={'Origin':origin,'X-CostPilot':'s9','Host':'127.0.0.1:8181',
                             'Content-Type':'application/json','Content-Length':str(len(b))}
            out=[]
            handler.send=lambda status,b=None,mime=None:out.append((status,json.loads(b) if b else None))
            handler.do_POST()
            return out[0]
        self.assertEqual(req({'op':'config'},'https://example.invalid')[0],403)
        self.assertEqual(req({'op':'config'})[1]['ai'],False)
        p=project()
        f=ROOT/'samples/led.epro2'
        p['docs'].append(req(dict(op='read',**data(f.name,f.read_bytes())))[1]['doc'])
        self.assertEqual(req(dict(op='confirm',project=p))[1]['file']['state'],'REQUIREMENTS_CONFIRMED')


if __name__=='__main__':
    start.verify()
    unittest.main(verbosity=2)
