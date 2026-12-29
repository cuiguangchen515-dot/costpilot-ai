import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import core_tools as c
import native25
from studio import handle_reopen


def call(raw,op):
    return handle_reopen(json.dumps(dict(op=op,archive=base64.b64encode(raw).decode())).encode())


class Tools27(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        td=TemporaryDirectory()
        cls.addClassCleanup(td.cleanup)
        cls.p=Path(td.name)/'CPAI1_ADC4_test27.epro2'
        c._materialize(c.CATALOG['ADC'][0],cls.p,organized=True)

    def change(self,edit):
        doc=c.docs(self.p)
        edit(doc)
        with TemporaryDirectory() as td:
            p=Path(td)/self.p.name
            c.bridge.encode(self.p,doc,p)
            return p.read_bytes()

    def test_external(self):
        for name,n in [('CP98_RC',8),('CP98_BUS4',49)]:
            raw=(c.ROOT/'refs99'/(name+'.epro2')).read_bytes()
            row=call(raw,'inventory')
            self.assertEqual(row['pads'],n)
            self.assertNotIn('session',row)
            self.assertTrue(row['readOnly'])
            self.assertEqual(call(raw,'polish')['status'],'BLOCKED')

    def test_attribute(self):
        def edit(doc):
            next(v for _,v in c.items(c.page(doc),'ATTR') if v['key']=='Nominal' and v.get('value'))['value']='changed'
        row=call(self.change(edit),'inventory')
        self.assertTrue(any('Nominal 不一致' in x['flags'] for x in row['rows']))

    def test_invalid(self):
        self.assertEqual(call(b'bad','inventory')['status'],'BLOCKED')
        self.assertEqual(call(b'bad','polish')['status'],'BLOCKED')

    def test_position(self):
        def edit(d):
            native25.silk(d)['C11']['y']+=1
        raw=self.change(edit)
        result=call(raw,'reopen')
        self.assertEqual(result['movedLabels'],['C11'])
        with TemporaryDirectory() as td:
            p=Path(td)/result['file']
            p.write_bytes(base64.b64decode(result['archive']))
            self.assertEqual(native25.silk(c.docs(p))['C11']['y'],native25.silk(c.docs(self.p))['C11']['y']+1)
        def far(d):
            native25.silk(d)['C11']['y']+=18
        self.assertEqual(call(self.change(far),'reopen')['status'],'BLOCKED')

    def test_style_twice(self):
        out=call(self.p.read_bytes(),'polish')
        self.assertEqual(out['layout27']['silks'],25)
        self.assertEqual(call(base64.b64decode(out['archive']),'polish')['reason'],'ALREADY_STYLED')
