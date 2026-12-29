"""Independent mutations on the delivered EPRO2 records and API, with no editor interaction."""
import sys,json,io,copy,zipfile,unittest,base64
from pathlib import Path
ROOT=Path(sys.argv.pop(1)).resolve()
sys.path.insert(0,str(ROOT/'brain'))
import pcb_design as bd, planning, intake
from intake_files import InputError

def sample(*history,name='greenhouse'):
    return planning.run(dict(design=json.loads((ROOT/'demos'/(name+'.design.json')).read_bytes()),
                             history=list(history)))['plan']

def request(q,ok=True,**kwargs):
    r=intake.handle(json.dumps(dict(op='pcb',saved=q,**kwargs),ensure_ascii=False).encode())
    assert r['status']==('OK' if ok else 'BLOCKED') and r['release'] is False,str(r)[:100]
    if not ok:assert not {'board','archive'}&set(r)
    return r

def read(r):
    return bd.c.bridge.docs(io.BytesIO(base64.b64decode(r['archive'])))

class TestPCB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q=sample()
        cls.a=request(cls.q)
        cls.l=sample('数量改为 200 套，增加蜂鸣器，切换到低成本方案',dict(sku='AHT20',fen=425))
        cls.b=request(cls.l)
    def test_both(self):
        for q,r,counts in [(self.q,self.a,(25,15,118,73)),(self.l,self.b,(28,16,122,79))]:
            b=r['board']
            self.assertEqual((len(b['parts']),len(b['nets']),len(b['pads']),sum(map(len,b['nets'].values()))),counts)
            self.assertEqual({t['layer'] for t in b['tracks']},{1,2})
            self.assertEqual(b['unconnected'],0)
            self.assertGreaterEqual(b['minGap'],.16)
            self.assertEqual(b['nativeDRC'],'NOT_RUN')
            self.assertFalse(b['release'] or b['approvedForFabrication'] or b['readyForAutomaticRouting'])
            self.assertEqual(request(q,archive=r['archive'],expected=b['sha256'])['checked']['pads'],counts[2])
            self.assertEqual(sum(p['ref']=='U1' and p['num']=='41' for p in b['pads']),9)
            self.assertEqual(sum(p['ref']=='J1' and p['num']=='SH' for p in b['pads']),4)
        self.assertEqual(self.b['board']['nets']['BEEP'],['U1.18','R11.1'])
        self.assertNotIn('BEEP',self.a['board']['nets'])
    def test_reproducible(self):
        self.assertEqual(self.a,request(self.q))
    def test_move(self):
        d=request(sample('SDA 改到 GPIO6'))['board']
        self.assertIn('U1.6',d['nets']['SDA'])
        self.assertNotIn('U1.4',d['nets']['SDA'])
        self.assertTrue(any(p['net']=='SDA' and p['ref']=='U1' and p['num']=='6' for p in d['pads']))
    def test_reject(self):
        for q in [sample('SDA 改到 GPIO5'),sample('高可靠性优先'),sample(name='robot'),sample('增加 LED')]:
            request(q,False)
        q=copy.deepcopy(self.q);q['release']=True
        request(q,False)
        q=copy.deepcopy(self.q);q['alternatives'][1]['pins']=[]
        request(q,False)
    def test_cross_file(self):
        request(self.l,False,archive=self.a['archive'],expected=self.a['board']['sha256'])
        request(self.q,False,archive='Zm9v',expected=self.a['board']['sha256'])
    def reject_doc(self,edit):
        doc=read(self.a)
        parts,nets,_=bd.bind(self.q)
        edit(bd.c.bridge.pcb_of(doc))
        with self.assertRaises(InputError):bd.audit(doc,parts,nets,self.a['board']['parts'])
    def test_disconnect(self):
        # Cut the long branch to the OLED header, not a stub contained in U1 copper.
        def cut(pc):
            segments=[r for r in pc if r[0]=='LINE' and r[2]['netName']=='SDA']
            pc.remove(max(segments,key=lambda r:abs(r[2]['endY']-r[2]['startY'])))
        self.reject_doc(cut)
    def test_inside_pad_is_not_open(self):
        doc=read(self.a)
        parts,nets,_=bd.bind(self.q)
        pc=bd.c.bridge.pcb_of(doc)
        stub=next(r for r in pc if r[0]=='LINE' and r[2]['netName']=='SDA')
        box=next(bd.rt.rect(p) for p in self.a['board']['pads'] if p['net']=='SDA' and p['ref']=='U1')
        for tag in ('start','end'):
            x,y=bd.xy(stub[2],tag)
            self.assertTrue(box[0]<x<box[2] and box[1]<y<box[3])
        pc.remove(stub)
        self.assertEqual(bd.audit(doc,parts,nets,self.a['board']['parts'])['unconnected'],0)
    def test_short(self):
        def mutate(pc):
            t=next(v for k,i,v in pc if k=='LINE' and v['netName']=='SDA')
            pc.append(('LINE','extra',dict(t,netName='GND',width=bd.mil(.26))))
        self.reject_doc(mutate)
    def test_via_removed(self):
        self.reject_doc(lambda pc:pc.remove(next(r for r in pc if r[0]=='VIA')))
    def test_unsynced_description(self):
        self.reject_doc(lambda pc:next(v for k,i,v in pc if k=='ATTR' and v['key']=='Description').update(value=''))
    def test_via_rule(self):
        self.reject_doc(lambda pc:next(v for k,i,v in pc if k=='RULE' and 'viaSize' in i)['ruleContext'].update(minInner=11))
    def test_wrong_pad(self):
        self.reject_doc(lambda pc:next(v for k,i,v in pc if k=='PAD_NET' and v['padNet']=='SCL').update(padNet='SDA'))
    def test_nc_wired(self):
        self.reject_doc(lambda pc:next(v for k,i,v in pc if k=='PAD_NET' and not v['padNet']).update(padNet='GND'))
    def test_antenna(self):
        def mutate(pc):
            v=next(v for k,i,v in pc if k=='LINE')
            v.update(startX=bd.mil(20),startY=-bd.mil(2),endX=bd.mil(24),endY=-bd.mil(2))
        self.reject_doc(mutate)
    def test_outline(self):
        self.reject_doc(lambda pc:next(v for k,i,v in pc if k=='POLY')['path'].__setitem__(3,42))
    def test_binding(self):
        self.reject_doc(lambda pc:next(v for k,i,v in pc if k=='COMPONENT')['attrs'].update({'Unique ID':'other'}))

if __name__=='__main__':unittest.main()
