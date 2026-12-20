"""Run with Python, passing old jlc/, unpacked Muse return web/, and revised jlc/."""
from pathlib import Path
import sys,json,unittest,tempfile,zipfile
from compare import compare,read,docs
from extract import split_record

class TestReturn(unittest.TestCase):
    def test_parser(self):
        h='{"type":"BLOB","id":"x||y"}'
        for suffix in ('||','|||'):
            self.assertEqual(split_record(h+suffix),(h,''))
        for suffix in ('','|'):
            self.assertRaises(ValueError,split_record,h+suffix)
        for suffix in ('','|'):
            v='{"v":"a||b|"}'
            self.assertEqual(split_record(h+'||'+v+suffix),(h,v))

    def test_empty_geometry_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            z=Path(t)/'empty.epro2'
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('x.epru','{"type":"DOCHEAD"}||{"docType":"PCB","uuid":"1"}|\n{"type":"LINE"}||')
            self.assertRaisesRegex(ValueError,'EPRU_EMPTY',docs,z)

    def test_real_exports(self):
        for tag in ('3V3','1V8','555'):
            with self.subTest(tag=tag):
                p=web/tag
                r=compare(tag,p/'after.epro2',old,p/'after.enet')
                for k,v in read(p/'compare-supplementary-fixed.log').items():self.assertEqual(r[k],v)
                self.assertTrue(r['twoGndFills'])
                self.assertEqual(r['enetComparison'],'MATCH')
                self.assertEqual(r['fieldComparison'],'MATCH')
                self.assertFalse(r['release'])
                self.assertEqual(compare(tag,old/r['reference'],old)['evidence'],'REVIEW')
                if tag!='555':
                    # Old after cannot serve as evidence for a new label location.
                    self.assertEqual(compare(tag,p/'after.epro2',new)['diff'],['labels'])

    def test_wrong_netlist(self):
        p=web/'3V3'
        r=compare('3V3',p/'after.epro2',old,web/'1V8'/'after.enet')
        self.assertIn('enet.bindings',r['diff'])
        with tempfile.TemporaryDirectory() as t:
            data=read(p/'after.enet')
            comp=next(iter(data['components'].values()))
            next(iter(comp['pinInfoMap'].values()))['net']='WRONG'
            file=Path(t)/'wrong.enet'
            file.write_text(json.dumps(data))
            self.assertIn('enet.pads',compare('3V3',p/'after.epro2',old,file)['diff'])

    def test_missing_fill(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'missing.epro2'
            with zipfile.ZipFile(web/'3V3'/'after.epro2') as orig,zipfile.ZipFile(p,'w') as out:
                for name in orig.namelist():
                    data=orig.read(name)
                    if name.endswith('.epru'):
                        lines=data.splitlines(keepends=True)
                        del lines[next(i for i,v in enumerate(lines) if v.startswith(b'{"type":"POURED"'))]
                        data=b''.join(lines)
                    out.writestr(name,data)
            r=compare('3V3',p,old)
            self.assertEqual(r['fillRecords'],1)
            self.assertEqual(r['evidence'],'REVIEW')

if __name__=='__main__':
    old,web,new=map(Path,sys.argv[1:])
    unittest.main(argv=sys.argv[:1],verbosity=2)
