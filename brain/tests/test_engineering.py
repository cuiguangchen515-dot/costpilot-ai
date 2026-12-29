import unittest
import json
from unittest.mock import patch
import tempfile
from pathlib import Path
from copy import deepcopy

import engineering as e
from studio import Studio


class S95(unittest.TestCase):
    def setUp(self):
        self.app=Studio()
        self.state=dict(session='',revision=0)
        self.text=json.loads((e.core.HERE/'demands.json').read_bytes())[1]['text']
        self.ask()

    def ask(self):
        r=self.send('ask',provider='mock',confirmed=False,text=self.text)
        self.state={k:r[k] for k in self.state}

    def send(self,op,**kw):
        return self.app.respond(dict(self.state,op=op,**kw))

    def preview(self,text='把 R1 改为 68 kΩ',version=0):
        return self.send('preview',version=version,text=text)

    def test_all_profiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            for family,profiles in e.core.CATALOG.items():
                for q in profiles:
                    f=Path(tmp)/(family+str(q.get('layers',''))+'.epro2')
                    c=e.core._materialize(q,f)
                    g=e.inspect(e.core.docs(f),family)
                    self.assertEqual(len(g['parts']),c['parts'])
                    for k in ('pins','tracks','vias'):
                        self.assertEqual(sum(len(v[k]) for v in g['nets'].values()),c[k])
                    self.assertEqual(bool(g['options']),family in ('RC','LED'))

    def test_undo_bytes_and_quote(self):
        base=self.send('generate')
        first=self.preview()
        self.assertEqual(first['plan']['impact']['nets'],['IN','OUT'])
        a=self.send('apply',ticket=first['ticket'],version=0)
        self.assertEqual(a['graph']['metric']['value'],156.034)
        self.assertEqual(self.send('demo',count=1)['reason'],'EDITED_BOM')
        b=self.preview('C1 换成 0603B103K500NT',1)
        edit=self.send('apply',version=1,ticket=b['ticket'])
        self.assertEqual(edit['graph']['metric']['value'],234.051)
        self.assertEqual(self.send('undo',version=2)['archive'],a['archive'])
        self.assertEqual(self.send('undo',version=3)['archive'],base['archive'])
        self.assertEqual(self.send('undo',version=4)['reason'],'NOTHING_TO_UNDO')

    def test_permissions(self):
        self.assertEqual(self.preview()['reason'],'GENERATION_REQUIRED')
        self.send('generate')
        a=self.preview()
        self.assertEqual(self.send('apply',version=0,ticket='')['reason'],'PREVIEW_REQUIRED')
        self.assertEqual(self.send('apply',version=0,ticket=a['ticket'])['status'],'BLOCKED')
        b=self.preview()
        self.assertEqual(self.send('apply',version=0,ticket=b['ticket'],file='x')['status'],'BLOCKED')
        self.assertEqual(self.send('apply',version=0,ticket=b['ticket'])['status'],'APPLIED')
        self.assertEqual(self.send('apply',version=0,ticket=b['ticket'])['reason'],'STALE_EDIT')
        self.ask()
        self.assertEqual(self.send('inspect')['reason'],'GENERATION_REQUIRED')

    def test_no_guess(self):
        base=self.send('generate')
        for cmd in ['移动 J1','去掉R1','不要把R1改为68k','C1改为68kΩ','R1改为68mΩ',
                    'R1改为68k且删除C1','R1改为68.0000000000000000000000000000000001k','R1改为10k',
                    'R2改为68k','R1改为0Ω','R1改为0603B103K500NT']:
            self.assertEqual(self.preview(cmd)['status'],'UNSUPPORTED',cmd)
        for cmd in ['C1','R1 改为 68']:
            self.assertEqual(self.preview(cmd)['status'],'NEEDS_INPUT')
        self.assertEqual(self.send('inspect')['sha256'],base['sha256'])

    def test_fail_closed(self):
        base=self.send('generate')
        ticket=self.preview()['ticket']
        with patch('editor.inspect',side_effect=ValueError('corrupt')):
            self.assertEqual(self.send('apply',version=0,ticket=ticket)['status'],'BLOCKED')
        self.assertEqual(self.send('inspect')['archive'],base['archive'])

    def test_drift(self):
        before=e.core.docs(e.core.HERE/'templates/CP73_RC_NATIVE.epro2')
        new=e.choices(before,'RC','R1')[1]
        for kind,key in [('LINE','width'),('PAD_NET','padNet'),('VIA','viaDiameter'),('POUR','netName')]:
            after=deepcopy(before)
            e.amend(after,'R1',new,'candidate')
            e.items(e.core.bridge.pcb_of(after),kind)[0][1][key]='drift'
            with self.assertRaisesRegex(ValueError,'UNRELATED_DRIFT'):
                e.verify_edit(before,after,'RC','R1',new,'candidate')
