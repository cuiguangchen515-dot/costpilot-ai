"""Run with the extracted runtime. No sockets, external models or editor automation."""
import base64,copy,csv,io,json,sys,unittest,zipfile,struct,zlib
from pathlib import Path
ROOT=Path(sys.argv.pop(1)).resolve()
sys.path.insert(0,str(ROOT/'brain'))
import delivery as de,planning,pcb_design as bd,review_gerber as ge,intake
from intake_files import InputError

def sample(low=False):
    edits=['数量改为 200 套，增加蜂鸣器，切换到低成本方案',dict(sku='AHT20',fen=425)] if low else []
    return planning.run(dict(design=json.loads((ROOT/'demos/greenhouse.design.json').read_bytes()),history=edits))['plan']
def encoded(b):return base64.b64encode(b).decode()
def png(i):
    # Synthetic solid test images exercise structure only. Never returned as evidence.
    def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',640,480,8,2,0,0,0))+
        chunk(b'IDAT',zlib.compress((b'\0'+bytes([i])*1920)*480))+chunk(b'IEND',b''))
class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q=sample()
        cls.low=sample(True)
        cls.a=de.run(dict(saved=cls.q))
        cls.zip=base64.b64decode(cls.a['archive'])
        cls.files=de.unzip(cls.zip,10000000,40)
        cls.parts=bd.bind(cls.q)[0]
        cls.board=json.loads(cls.files['reports/board.json'])
        cls.v=de.select(cls.q)
    def test_report(self):
        r=self.a['report']
        self.assertEqual(len(self.files),20)
        self.assertEqual(r['local']['unassigned'],34)
        self.assertEqual(r['evidence']['status'],'MISSING')
        self.assertEqual(r['native']['status'],'MISSING')
        self.assertEqual(r['nativeDRC'],'NOT_VERIFIED')
        self.assertFalse(r['release'] or r['approvedForFabrication'])
        self.assertIsNone(r['verifiedSavings'])
        self.assertEqual(r['quoteStatus'],'INCOMPLETE')
    def test_manifest(self):
        rows=self.files['sha256sums'].decode().splitlines()
        self.assertEqual(len(rows),len(self.files)-1)
        for row in rows:
            h,k=row.split('  ',1)
            self.assertEqual(de.sha(self.files[k.lower()]),h)
    def test_csv(self):
        records=lambda name:list(csv.reader(io.StringIO(self.files['tables/'+name+'.csv'].decode('utf-8-sig'))))[1:]
        self.assertEqual({row[0] for row in records('bom')},{p['ref'] for p in self.parts})
        bom=records('bom')
        self.assertEqual(sum(r[6]=='CANDIDATE' for r in bom),21)
        self.assertEqual(sum(r[6]=='NEEDS_SPEC' for r in bom),3)
        self.assertTrue(all(not r[8] and r[11] for r in bom if r[6]=='NEEDS_SPEC'))
        self.assertTrue(all(r[5]=='未核准' for r in bom))
        self.assertEqual(sum(r[6]=='LIFECYCLE_HOLD' for r in bom),1)
        self.assertEqual(len(records('pins')),107)
        self.assertEqual(len(records('placement')),25)
        self.assertEqual(sum(int(r[4]) for r in records('estimate')),self.v['estimate'])
        self.assertIn("'=A1",de.csv_file([['=A1']]).decode())
    def test_layers(self):
        layers={k:ge.readback(v) for k,v in self.files.items() if k.endswith('.gbr')}
        self.assertEqual(len(layers),7)
        get=lambda k:layers['gerber-review/'+k+'.gbr']
        self.assertEqual(len(get('plated')),41)
        self.assertEqual(sum(b!=None for a,p,b in get('plated')),4)
        self.assertEqual(len(get('mask-top')),118)
        self.assertEqual(len(get('mask-bot')),11)
        self.assertEqual(sum(b!=None for k in ('copper-top','copper-bot') for a,p,b in get(k)),209)
        self.assertIn((('R',1.2,.8),(6000000,22750000),None),get('copper-top'))
        self.assertEqual(get('profile')[-1][-1],get('profile')[0][1])
        with self.assertRaises(InputError):ge.readback(self.files['gerber-review/plated.gbr'][:-6])
    def test_comparison(self):
        diff=de.difference(self.low,bd.bind(self.low)[0],self.q)
        self.assertIn('BZ1',diff['added']);self.assertIn('F1',diff['removed'])
        self.assertIn('U2',diff['changed'])
        self.assertTrue(any(x.startswith('U1.18 ') for x in diff['wires']))
        self.assertIsNone(diff['verifiedSavings'])
    def test_blocked(self):
        for args in [dict(native='x'),dict(enet='x'),dict(evidence='x'),dict(previous=self.low|{'release':True})]:
            r=intake.handle(de.pack(dict(op='delivery',saved=self.q,**args)))
            self.assertEqual(r['status'],'BLOCKED')
            self.assertNotIn('archive',r)
    def test_erc(self):
        bad=copy.deepcopy(self.parts)
        next(p for a in bad if a['ref']=='U3' for p in a['pins'] if p['label']=='SDA')['net']='SCL'
        with self.assertRaisesRegex(InputError,'U3.SDA'):de.evaluate(bad,self.v)
        with self.assertRaisesRegex(InputError,'U2'):de.evaluate(self.parts,self.v|{'logicMa':99999})
    def test_savings_tamper(self):
        q=copy.deepcopy(self.q);q['alternatives'][1]['estimate']=1
        with self.assertRaises(InputError):de.select(q)
    def test_duplicate_path(self):
        for d in [{'../plan':b'x'},{'A':b'x','a':b'y'},{'a/b':b'x'*1000}]:
            with self.assertRaises(InputError):de.unzip(de.zip_files(d),10,10)
    def test_evidence(self):
        f=de.evidence_form(self.q)
        f.update(editor='TEST',reviewer='TEST',firstTime='2026-01-01 00:00:01',secondTime='2026-01-01 00:00:02',
            firstChecks=126,secondChecks=126,firstErrors=0,secondErrors=0,airwires=0,schematicErrors=0)
        pics={n:png(i) for i,n in enumerate(f['screenshots'])}
        def test(images,**updates):return de.evidence(encoded(de.zip_files(images|{'record.json':de.pack(f|updates)})),self.q)
        self.assertEqual(test(pics)['status'],'PENDING_HUMAN')
        for update in [dict(secondErrors=1),dict(airwires=1),dict(firstChecks=0),dict(firstTime=f['secondTime']),dict(planDigest='bad')]:
            with self.assertRaises(InputError):test(pics,**update)
        with self.assertRaises(InputError):test(pics|{'nets.png':pics['closed.png']})
        with self.assertRaises(InputError):test(pics|{'erc.png':b'x'})
    def test_verify(self):
        r=de.run(dict(saved=self.q,verify=self.a['archive']))
        self.assertEqual(r['checked']['sha256'],de.sha(self.zip))
    def test_modified_zip(self):
        altered=de.zip_files(self.files|{'tables/bom.csv':b'wrong'})
        with self.assertRaises(InputError):de.run(dict(saved=self.q,verify=encoded(altered)))
if __name__=='__main__':unittest.main()
