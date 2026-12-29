import unittest
import tempfile
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch

import bus_layout as b
from editor import Editor
from bus_layout import c,q


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.paths={}
        for params in c.CATALOG['BUS']:
            layers=params['layers']
            path=Path(cls.tmp.name)/('CPAI1_BUS%d_0011223344.epro2'%layers)
            c._materialize(params,path)
            cls.paths[layers]=path

    def test_profiles(self):
        for n,groups,score,holes in [(4,[3,4],88.6,33),(6,[3],87.1,38)]:
            with self.subTest(layers=n):
                p=self.paths[n]
                ed=Editor('BUS',p.name,p.read_bytes())
                r=ed.run(dict(op='layout',version=0,sha256=c.bridge.sha(p)))
                self.assertEqual(r['status'],'CANDIDATE')
                self.assertEqual(r['layout']['sharedVcc'],groups)
                self.assertEqual(r['layout']['c1To'],[12,16])
                self.assertEqual(r['quality']['score'],score)
                self.assertEqual(r['quality']['metrics']['vias'],holes)
                self.assertEqual(r['quality']['metrics']['aligned'],7)
                self.assertEqual(r['quality']['gate'],'PENDING_NATIVE_DRC')
                self.assertEqual(r['nativeDRC'],'NOT_RUN')
                self.assertFalse(r['release'])
                self.assertEqual(ed.stack[0].data,p.read_bytes())
                self.assertEqual((len(ed.stack),ed.version),(1,0))

    def test_collision_on_bottom_or_inner_signal(self):
        for n,g in [(4,2),(6,2),(6,4)]:
            d=c.docs(self.paths[n])
            rows=b.change(d,(12,16),[g])
            with self.assertRaisesRegex(ValueError,'LOCAL_CLEARANCE'):
                b.inspect_copper(d,rows)

    def test_c1_clearance(self):
        d=c.docs(self.paths[4])
        rows=b.change(d,(10,16),[3])
        with self.assertRaisesRegex(ValueError,'LOCAL_CLEARANCE'):
            b.inspect_copper(d,rows)

    def test_drift(self):
        before=c.docs(self.paths[4])
        for kind,key in [('LINE','width'),('VIA','holeDiameter'),('PAD_NET','padNet'),
                         ('POUR','netName'),('COMPONENT','x')]:
            d=deepcopy(before)
            rows=b.change(d,(12,16),[3])
            q.items(c.bridge.pcb_of(d),kind)[0][1][key]='bad'
            with self.assertRaisesRegex(ValueError,'UNRELATED_DRIFT'):
                b.allowed(before,d,rows,[3])

    def test_disconnect(self):
        d=c.docs(self.paths[6])
        rows=b.change(d,(12,16),[3])
        lines=dict(q.items(c.bridge.pcb_of(d),'LINE'))
        lines[rows[0][0]]['endX']+=500
        with self.assertRaisesRegex(ValueError,'BRANCH'):
            b.inspect_copper(d,rows)

    def test_wrong_input(self):
        p=self.paths[4]
        with self.assertRaisesRegex(ValueError,'SOURCE_DRIFT'):
            b.make(p,self.tmp.name,'bad',6)
        self.assertFalse((Path(self.tmp.name)/'bad.epro2').exists())

    def test_stale_or_unsupported(self):
        p=self.paths[4]
        for family,version,digest in [('LED',0,c.bridge.sha(p)),('BUS',1,c.bridge.sha(p)),('BUS',0,'old')]:
            editor=Editor(family,p.name,p.read_bytes())
            r=editor.run(dict(op='layout',version=version,sha256=digest))
            self.assertEqual(r['status'],'BLOCKED')
            self.assertNotIn('archive',r)

    def test_no_feasible(self):
        with patch.object(b,'inspect_copper',side_effect=ValueError('LOCAL_CLEARANCE_PAD')):
            with self.assertRaisesRegex(ValueError,'NO_FEASIBLE_LAYOUT'):
                b.search(c.docs(self.paths[4]))

    def test_silk_projection(self):
        board=c.bridge.pcb_of(c.docs(self.paths[4]))
        self.assertEqual(b.projections(board),[])
        v=q.items(board,'LINE')[0][1]
        b.place(v,(10,14.5),'start')
        self.assertIn('C1',b.projections(board))
