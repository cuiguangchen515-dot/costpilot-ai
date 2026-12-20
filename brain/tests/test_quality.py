import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy

import core_tools as c
import quality as q
import lettering
from editor import Editor


class Geometry(unittest.TestCase):
    def setUp(self):
        self.src=c.HERE/'templates/CP73_LED_NATIVE.epro2'
        self.led=c.docs(self.src)
        self.doc=c.docs(c.HERE/'templates/CP73_RC_NATIVE.epro2')
        self.pcb=c.bridge.pcb_of(self.doc)
        self.refs=[v for _,v in c.items(self.pcb,'ATTR') if v['key']=='Designator']

    def expect(self,code):
        result=q.evaluate(self.doc)
        self.assertEqual(result['gate'],'BLOCKED')
        self.assertIn(code,{i['kind'] for i in result['issues']})

    def test_no_release(self):
        r=q.evaluate(self.doc)
        self.assertFalse(r['release'])
        self.assertEqual(r['gate'],'PENDING_NATIVE_DRC')
        self.assertEqual(r['metrics']['tracks'],13)
        self.assertEqual(r['metrics']['vias'],4)

    def test_hidden(self):
        self.refs[0]['valueVisible']=False
        self.expect('SILK_HIDDEN')

    def test_hidden_net(self):
        next(x for _,x in c.items(c.page(self.doc),'ATTR') if x['key']=='Name' and x['valueVisible'])['valueVisible']=False
        self.expect('SCH_HIDDEN')

    def test_silk_pad_and_body(self):
        v=self.refs[0]
        comp,a=c.attrs(self.pcb)[v['value']]
        pad=c.items(self.doc['FOOTPRINT',a['Footprint']],'PAD')[0][1]
        v['x'],v['y']=q.shift(comp,pad['centerX'],pad['centerY'])
        self.expect('SILK_PAD')
        self.expect('SILK_BODY')

    def test_silk_via(self):
        via=c.items(self.pcb,'VIA')[0][1]
        self.refs[0].update(x=via['centerX'],y=via['centerY'])
        self.expect('SILK_VIA')

    def test_edge(self):
        self.refs[0]['x']=0
        self.expect('BOARD_EDGE')

    def test_collision(self):
        self.refs[1].update(x=self.refs[0]['x'],y=self.refs[0]['y'])
        self.expect('SILK_OVERLAP')

    def test_sheet_frame(self):
        c.items(c.page(self.doc),'TEXT')[0][1]['x']=0
        self.expect('SHEET_EDGE')

    def test_overlap(self):
        rows=c.items(c.page(self.doc),'TEXT')
        rows[1][1]['y']=rows[0][1]['y']
        self.expect('TEXT_OVERLAP')

    def test_length_and_angle(self):
        start=q.evaluate(self.doc)
        line=next(x for _,x in c.items(self.pcb,'LINE') if x['netName']=='IN')
        line['endX']+=2000
        line['endY']+=13
        r=q.evaluate(self.doc)
        self.assertGreater(r['metrics']['lengthMm'],start['metrics']['lengthMm'])
        self.assertGreater(r['metrics']['offAxis'],0)
        self.assertLess(r['points']['routing'],start['points']['routing'])

    def test_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'bad.epro2'
            path.write_bytes(b'bad')
            self.assertEqual(q.assess(path)['decision'],'UNKNOWN')
            self.assertEqual(q.assess(path)['gate'],'BLOCKED')

    def test_shared_arrow(self):
        before=deepcopy(self.led)
        result=q.evaluate(before)
        self.assertEqual([v['kind'] for v in result['issues']],['FLAG_OVERFLOW']*2)
        changed=lettering.propose(self.led)
        self.assertEqual(len(changed),9)
        self.assertEqual(q.evaluate(self.led)['gate'],'PENDING_NATIVE_DRC')
        self.assertEqual(c.bridge.pcb_of(before),c.bridge.pcb_of(self.led))

    def test_reject_unrelated(self):
        after=deepcopy(self.led)
        changes=lettering.propose(after)
        for (k,_),rows in after.items():
            if k in ('PCB','SCH','SCH_PAGE','BOARD'):
                c.items(rows,'META')[0][1]['title']='tmp'
        lettering.verify(self.led,after,changes,'tmp')
        c.items(c.bridge.pcb_of(after),'LINE')[0][1]['width']*=2
        with self.assertRaisesRegex(ValueError,'UNRELATED_DRIFT'):
            lettering.verify(self.led,after,changes,'tmp')

    def test_candidate_is_separate(self):
        editor=Editor('LED',self.src.name,self.src.read_bytes())
        orig=editor.stack[-1]
        req=dict(op='lettering',version=0,sha256=orig.digest)
        self.assertEqual(editor.run(dict(req,sha256='invalid'))['reason'],'STALE_EDIT')
        out=editor.run(req)
        self.assertEqual(out['status'],'CANDIDATE')
        self.assertEqual(out['quality']['sha256'],out['sha256'])
        self.assertEqual(editor.stack,[orig])
        self.assertEqual(editor.version,0)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.identity=dict(sha256='a'*64,file='sample.epro2',family='LED')
        self.g=q.assess(c.HERE/'templates/CP73_RC_NATIVE.epro2')
        self.identity['sha256']=self.g['sha256']
        self.facts=dict(self.identity,first=dict(items=126,errors=0,ratsnest=0),
                        second=dict(items=126,errors=0,ratsnest=0),saved=True,closedBoth=True,
                        reopened=True,noManualEdits=True,textClear=True,silkClear=True)

    def test_positive_is_still_pending(self):
        self.assertEqual(q.acceptance(self.g,self.facts,self.identity),'RECORDS_MATCH_PENDING_VISUAL_REVIEW')

    def test_incomplete_or_changed(self):
        for k in self.facts:
            for v in (None,False,1):
                bad=dict(self.facts,**{k:v})
                self.assertTrue(q.acceptance(self.g,bad,self.identity).startswith('BLOCKED'),k)

    def test_drc_values_and_types(self):
        for k in ('first','second'):
            for key,v in [('items',125),('items',126.0),('errors',1),('ratsnest',1),('errors',False)]:
                f=deepcopy(self.facts)
                f[k][key]=v
                self.assertTrue(q.acceptance(self.g,f,self.identity).startswith('BLOCKED'))

    def test_low_scores_and_missing_geometry(self):
        for g in [dict(self.g,score=84.9),dict(self.g,decision='UNKNOWN'),dict(self.g,threshold=70),
                  dict(self.g,issues=[dict(kind='SILK_BODY')]),dict(self.g,release=True)]:
            self.assertEqual(q.acceptance(g,self.facts,self.identity),'BLOCKED_GEOMETRY')
