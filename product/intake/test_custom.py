from pathlib import Path
import json,sys,copy,io,unittest,zipfile,base64
sys.path.insert(0,str(Path(sys.argv.pop(1)).resolve()/'brain'))
import custom_board as cb,intake
from intake_files import InputError

def specs():
    return [{k:t for k,t in v.items() if k!='title'} for v in cb.EXAMPLES]
def make(v):return cb.run(dict(action='build',spec=v))
def request(v,action='build',**kw):
    return intake.handle(json.dumps(dict(op='custom',action=action,spec=v,**kw)).encode())

class Custom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v=specs()[0];cls.r=make(cls.v)
    def test_native_parameters(self):
        import tempfile
        de=cb.de
        raw=base64.b64decode(self.r['nativeFile'])
        doc=de.c.bridge.docs(io.BytesIO(raw));pc=de.c.bridge.pcb_of(doc)
        board=self.r['board'];parts=self.r['parts']
        rows={}
        for key,inst in de.items(pc,'COMPONENT'):
            attr=de.c.children(pc,key)
            ref=attr['Designator'];attr['Value']=attr['Nominal']
            attr.update({k:inst['attrs'][k] for k in ('Channel ID','Unique ID')})
            nets=next(a['map'] for a in board['parts'] if a['ref']==ref)
            rows[ref]=dict(props=attr,pinInfoMap={n:dict(number=n,net=net) for n,net in nets.items()})
        def verify(data):
            return de.verify_native(data,de.pack(dict(components=rows)),raw,parts,board)
        self.assertEqual(verify(raw)['status'],'MATCH')
        props=rows['R1']['props']
        for key in ('Value','Nominal'):
            old=props[key];props[key]='36k'
            with self.assertRaises(InputError):verify(raw)
            props[key]=old
        page=next(records for (t,_),records in doc.items() if t=='SCH_PAGE')
        field=next(v for t,_,v in page if t=='ATTR' and v.get('key')=='Value')
        field['value']='STALE'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/board['filename']
            de.c.bridge.encode(cb.sn.TEMPLATE,doc,path)
            with self.assertRaisesRegex(InputError,'原理图页'):verify(path.read_bytes())

    def test_triplet(self):
        for s,count in zip(specs(),[8,16,28]):
            out=request(s);self.assertEqual(out['status'],'OK')
            b=out['board']
            self.assertEqual((b['width'],b['height'],len(b['pads']),b['unconnected']),(s['width'],s['height'],count,0))
            self.assertEqual(len(b['gerber']),7);self.assertFalse(b['approvedForFabrication'])
            self.assertIsNone(b['verifiedSavings'])
            z=zipfile.ZipFile(io.BytesIO(base64.b64decode(out['archive'])))
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read('Project/'+b['filename']),base64.b64decode(out['nativeFile']))
            for row in z.read('SHA256SUMS').decode().splitlines():
                h,k=row.split('  ',1);self.assertEqual(h,cb.de.sha(z.read(k)))
            self.assertEqual(request(s,'verify',verify=out['archive'])['checked']['sha256'],out['sha256'])
    def test_new_input(self):
        s=dict(qty=47,width=53,height=28,csv=cb.HEADER+"""
J8,PORT_A,HDR3,TX RX GND,4,14,90
R17,100R,0805,TX SEND,,,
R18,100R,0805,RX RECV,,,
J9,PORT_B,HDR3,RECV SEND GND,49,14,90""")
        b=make(s)['board']
        self.assertEqual(set(b['nets']['SEND']),{'R17.2','J9.2'})
        self.assertEqual(b['parts'][3]['x'],49)
        self.assertEqual(b['width'],53)
        self.assertNotIn('U1',[a['ref'] for a in b['parts']])
        self.assertEqual(b['unconnected'],0)
    def test_resize(self):
        b=make(dict(self.v,width=45,height=34))['board']
        self.assertNotEqual(b['digest'],self.r['board']['digest'])
        self.assertEqual((b['width'],b['height']),(45,34))
        self.assertEqual(make(self.v)['sha256'],self.r['sha256'])
    def test_footprint_geometry(self):
        for p in ['0402','0603','0805','1206','SOD123','SW2','SOT23','SOT23-5','AHT20']+['HDR'+str(i) for i in range(2,13)]+[k+str(i) for k in ['SOIC','DIP','TSSOP'] for i in (8,14,16)]:
            pads=cb.lands(p)
            self.assertEqual(sorted(r[0] for r in pads),list(range(1,len(pads)+1)))
            for j,(_,x,y,w,h,*hole) in enumerate(pads):
                for _,u,v,a,b,*_ in pads[:j]:
                    self.assertGreaterEqual(max(abs(x-u)-(w+a)/2,abs(y-v)-(h+b)/2),.16)
    def test_reject(self):
        for old,new in [('J2,','J1,'),('IN OUT','IN OUT EXTRA'),('IN OUT','IN NOWHERE'),('IN OUT','IN IN'),
                ('IN OUT','in OUT'),('0603','QFN'),('28,11','4,11'),('28,11','0,0'),('4,11,90','4,,90'),('1k','=1+1'),('GND','?')]:
            r=request(dict(self.v,csv=self.v['csv'].replace(old,new,1)))
            self.assertEqual(r['status'],'BLOCKED',(old,new));self.assertNotIn('archive',r)
    def test_input_limits(self):
        for k,v in [('width',1),('height',100),('qty',0),('width',True),('extra','unsupported')]:
            self.assertEqual(request(self.v|{k:v})['status'],'BLOCKED')
    def test_tamper(self):
        self.assertEqual(request(self.v,'verify',verify=self.r['archive'][:-12])['status'],'BLOCKED')
        self.assertEqual(request(self.v|{'qty':42},'verify',verify=self.r['archive'])['status'],'BLOCKED')
    def test_content_compare(self):
        def pack(d):
            f=io.BytesIO()
            with zipfile.ZipFile(f,'w',compression=zipfile.ZIP_STORED) as z:
                for k,b in d.items():z.writestr(k,b)
            return f.getvalue()
        files=cb.contents(base64.b64decode(self.r['archive']),10_000_000,17)
        def compare():
            blob=base64.b64encode(pack(files)).decode()
            return request(self.v,'compare',verify=blob)
        got=compare()['comparison']
        self.assertFalse(got['byteMatch']);self.assertEqual(got['engineering'],'MATCH')
        self.assertEqual(request(self.v,'verify',verify=base64.b64encode(pack(files)).decode())['status'],'BLOCKED')
        def resign():
            files['SHA256SUMS']=''.join(cb.de.sha(b)+'  '+k+'\\n' for k,b in sorted(files.items()) if k!='SHA256SUMS').encode()
        for k in ['Tables/BOM.csv','Tables/quotes.json','Reports/board.json','SHA256SUMS','Gerber-REVIEW/Profile.gbr']:
            prev=files[k];files[k]+=b'x'
            if k!='SHA256SUMS':resign()
            self.assertEqual(compare()['status'],'BLOCKED',k)
            files[k]=prev;resign()
        doc=next(k for k in files if k.endswith('.epro2'))
        nested=cb.contents(files[doc],6_000_000,2)
        nested['project2.json']+=b'x';files[doc]=pack(nested);resign()
        self.assertEqual(compare()['status'],'BLOCKED')
    def test_enet(self):
        row=dict(props={'Designator':'R9','Nominal':'1k','Origin Footprint':'CostPilot:GEN_0603'},
             pinInfoMap={'2':dict(number='2',net='OUT'),'1':dict(number='1',net='IN')})
        def parse():return cb.enet(json.dumps(dict(components={'item':row})))['csv']
        self.assertIn('IN OUT',parse());self.assertIn('0603',parse())
        row['props']['Origin Footprint']='external';self.assertIn('?',parse())
        row['pinInfoMap']['1']['net']='NC'
        with self.assertRaises(InputError):parse()
    def test_see_board_bom(self):
        form=request(self.v,'stock')['form']
        self.assertEqual(form['digest'],self.r['board']['digest'])
        self.assertEqual([len(o['items']) for o in form['options']],[4]*3)
    def test_combinations(self):
        import itertools
        for n in range(1,5):
            for keys in itertools.combinations(['rc','sensor','led','uart'],n):
                spec=cb.modules(list(keys))
                if not cb.bench.executable():
                    with self.assertRaisesRegex(InputError,'ngspice'):make(spec)
                    continue
                b=make(spec)['board']

                self.assertEqual(b['unconnected'],0,keys)
                self.assertEqual(b['quality']['labelBoxes'],len(b['parts']))
                self.assertEqual('U1' in [a['ref'] for a in b['parts']],'sensor' in keys)
    def test_open_pin(self):
        b=specs()[1]
        self.assertEqual(request(dict(b,csv=b['csv'].replace('NC VDD','GND VDD')))['status'],'BLOCKED')

if __name__=='__main__':unittest.main()
