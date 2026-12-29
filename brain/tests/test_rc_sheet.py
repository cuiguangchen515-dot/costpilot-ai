"""C3 layout, native readback, edits and negative cases."""
from copy import deepcopy
import tempfile
import unittest
from pathlib import Path
import core_tools as core
import engineering as e
import quality
import rc_sheet as rc
from editor import Editor
from studio import geometry


class ReadableRC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.path=Path(temp.name)/'CP99_C3_RC.epro2'
        core._materialize(dict(id='RC',hz=1060,width=27,height=16),cls.path)
        cls.base=core.docs(cls.path)

    def setUp(self):
        self.doc=deepcopy(self.base)
        self.sheet=core.page(self.doc)

    def test_rc_ownership(self):
        result=rc.audit(self.doc)
        self.assertEqual(result['pinMap'],core.pins('RC'))
        self.assertEqual((result['segments'],result['nets'],result['junctions']),(11,3,2))
        self.assertEqual(len(core.items(self.sheet,'COMPONENT')),5)
        self.assertEqual(quality.assess(self.path)['issues'],[])
        snap=geometry(self.path)['schematic']
        self.assertEqual(snap['hz'],1061.033)
        self.assertEqual(sorted(snap['joints']),[[650,300,'OUT'],[650,480,'GND']])

    def test_board_copy(self):
        original=core.docs(core.HERE/'templates/CP73_RC_NATIVE.epro2')
        self.assertEqual(self.doc.keys(),original.keys())
        board=core.attrs(core.bridge.pcb_of(original))
        for ref,channel in {'J1':'$1ie2','R1':'$1ie3','C1':'$1ie4','J2':'$1ie5'}.items():
            board[ref][0]['attrs']['Channel ID']=channel
        for k in original:
            if k[0]=='PCB':
                e.one(v for _,v in core.items(original[k],'META'))['title']=self.path.stem
            if k[0] in ('PCB','FOOTPRINT'):
                self.assertEqual(self.doc[k],original[k])

    def test_stale_template_channels(self):
        board=core.attrs(core.bridge.pcb_of(self.doc))
        for ref,ch in zip(('J1','R1','C1','J2'),('$1ie10','$1ie11','$1ie12','$1ie13')):
            board[ref][0]['attrs']['Channel ID']=ch
        with self.assertRaisesRegex(ValueError,'C3_CHANNEL_ID J1'):rc.audit(self.doc)

    def test_swapped_channels(self):
        board=core.attrs(core.bridge.pcb_of(self.doc))
        a,b=(board[key][0]['attrs'] for key in ('C1','J2'))
        a['Channel ID'],b['Channel ID']=b['Channel ID'],a['Channel ID']
        with self.assertRaisesRegex(ValueError,'C3_CHANNEL_ID C1'):rc.audit(self.doc)

    def test_wrong_owner(self):
        core.attrs(core.bridge.pcb_of(self.doc))['R1'][0]['attrs']['Unique ID']='mismatch'
        with self.assertRaisesRegex(ValueError,'C3_CHANNEL_OWNER R1'):rc.audit(self.doc)

    def test_instance_order(self):
        a,b=[j for j,(t,k,_) in enumerate(self.sheet) if t=='COMPONENT' and k in ('ie63','ie73')]
        self.sheet[a],self.sheet[b]=self.sheet[b],self.sheet[a]
        with self.assertRaisesRegex(ValueError,'C3_CHANNEL_ORDER'):rc.audit(self.doc)

    def test_frame_edit_undo(self):
        self.assertNotIn('CP72_RC',str(self.doc))
        editor=Editor('RC',self.path.name,self.path.read_bytes())
        for n,cmd in enumerate(('R1=68k','C1=10nF')):
            res=editor.run(dict(op='preview',text=cmd,version=n))
            self.assertEqual(res['status'],'PREVIEW')
            state=editor.run(dict(op='apply',version=n,ticket=res['ticket']))
            self.assertEqual(state['status'],'APPLIED')
            with tempfile.TemporaryDirectory() as tmp:
                doc=core.docs(editor.stack[-1].write(Path(tmp)))
            self.assertEqual(rc.audit(doc)['pinMap'],rc.PINS)
            self.assertEqual(rc.frame(doc)[0]['File']['value'],Path(state['file']).stem)
            self.assertNotIn(self.path.stem,str(core.page(doc)))
            self.assertEqual(state['graph']['schematic']['hz'],[156.034,234.051][n])
        editor.run(dict(op='undo',version=2))
        editor.run(dict(op='undo',version=3))
        self.assertEqual(editor.stack[-1].data,self.path.read_bytes())

    def test_stale_title(self):
        rc.frame(self.doc)[2]['File']=' CP72_RC'
        with self.assertRaisesRegex(ValueError,'C3_FRAME'):rc.audit(self.doc)

    def test_open(self):
        self.sheet.remove(next(r for r in self.sheet if r[0]=='LINE'))
        with self.assertRaisesRegex(ValueError,'C3_SEGMENTS'):rc.audit(self.doc)

    def test_cross_net(self):
        edges=[v for _,v in core.items(self.sheet,'LINE')]
        edges[3]['lineGroup']=edges[-1]['lineGroup']
        with self.assertRaisesRegex(ValueError,'C3_SHORT'):rc.audit(self.doc)

    def test_cap_pins_swapped(self):
        lib=self.doc['SYMBOL',e.slot(self.doc,'C1')[0]['Symbol']]
        for _,pin in core.items(lib,'PIN'):
            pin['y']*=-1
        with self.assertRaisesRegex(ValueError,'C3_PIN_NET'):rc.audit(self.doc)

    def test_hidden_net(self):
        next(v for _,v in core.items(self.sheet,'ATTR') if v['key']=='NET')['valueVisible']=False
        with self.assertRaisesRegex(ValueError,'C3_NET_LABEL'):rc.audit(self.doc)
