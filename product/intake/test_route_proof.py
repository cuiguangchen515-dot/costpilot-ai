"""Offline regression for the route comparison. No workbench process or network."""
from pathlib import Path
import io,sys,tempfile,unittest,warnings,zipfile
from unittest.mock import patch
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from route_proof import check_project,runtime,PINS,sha

def pack(rows,host=0,codec=8):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,raw in rows:
            entry=zipfile.ZipInfo(name,(2026,12,18,0,0,0))
            entry.create_system=host
            z.writestr(entry,raw,compress_type=codec)
    return buf.getvalue()

class Proof(unittest.TestCase):
    def setUp(self):
        self.rows=[('project2.json',b'{"title":"Q"}'),('Q.epru',b'R1,1k,VCC,GND')]
        self.ref=pack(self.rows)
        fixture=dict(file='Q.epro2',archive=sha(self.ref),members={k:sha(v) for k,v in self.rows})
        pin=patch.dict(PINS,Q=fixture)
        pin.start()
        self.addCleanup(pin.stop)
    def test_host_byte_or_codec_only(self):
        self.assertTrue(check_project('Q',self.ref,sha(self.ref),original=True)['byteMatch'])
        for alt in (pack(self.rows,3),pack(self.rows,0,0)):
            result=check_project('Q',alt,sha(alt))
            self.assertEqual(result['content'],'MATCH')
            self.assertFalse(result['byteMatch'])
            with self.assertRaisesRegex(ValueError,'original archive'):check_project('Q',alt,sha(alt),original=True)
    def test_reject_content_drift_even_when_archive_digest_updated(self):
        for i in range(2):
            rows=self.rows[:]
            key,raw=rows[i]
            rows[i]=(key,raw[:-1]+b'X')
            changed=pack(rows,3)
            with self.assertRaisesRegex(ValueError,'content drift'):check_project('Q',changed,sha(changed))
    def test_reject_structure_drift(self):
        a,b=self.rows
        for rows in ([a],[a,b,('unexpected',b'extra')],[a,('OTHER.epru',b[1])],[a,a]):
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',UserWarning)
                raw=pack(rows)
            with self.assertRaises(ValueError):check_project('Q',raw,sha(raw))
    def test_reject_bad_archive_and_wrong_reported_digest(self):
        with self.assertRaises(ValueError):check_project('Q',b'not a zip',sha(b'not a zip'))
        with self.assertRaises(ValueError):check_project('Q',self.ref,'0'*64)
    def test_runtime_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            src=base/'product/intake'
            for target in (base,src/'CostPilot'):
                mod=target/'brain/custom_board.py'
                mod.parent.mkdir(parents=True)
                mod.touch()
                self.assertEqual(runtime(src,[]),target)
            self.assertEqual(runtime(src,[str(base)]),base)
            with self.assertRaises(ValueError):runtime(src,[str(src/'missing')])
            with self.assertRaises(ValueError):runtime(src,['bad','extra'])
    def test_reference_or_repacked_projects(self):
        if not (here/'CostPilot').is_dir():
            self.skipTest('Packaged samples only. Source CI exercises the generated candidates.')
        for name in ('V33','Eight','Nine'):
            pin=PINS[name]
            raw=(here/('Mixed' if name=='Eight' else 'Cases')/pin['file']).read_bytes()
            orig=check_project(name,raw,pin['archive'],original=True)
            self.assertTrue(orig['byteMatch'])
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                rows=[(i.filename,z.read(i)) for i in z.infolist()]
            unix=pack(rows,3)
            self.assertEqual(check_project(name,unix,sha(unix))['content'],'MATCH')
            for i in range(2):
                diff=rows[:]
                k,b=diff[i]
                diff[i]=(k,b[:-1]+bytes([b[-1]^1]))
                mutated=pack(diff,3)
                with self.assertRaisesRegex(ValueError,'content drift'):check_project(name,mutated,sha(mutated))

if __name__=='__main__':unittest.main()
