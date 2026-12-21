"""Run against unpacked S87 kit, R1 kit, R1 return, R2 kit and S87 return."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from review import review, compare_records, audit_links, docs, pcb_of, items
from finish import inspect_pair, FILES, read
from join import join

original, kit, ret, follow, first = map(Path, sys.argv[1:6])
del sys.argv[1:6]


class TestR2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.spec = read(follow/'spec.json')

    def test_current(self):
        rows = list(review(original,kit,ret)['groups'].values())
        self.assertEqual(sum(r['delta']['preserved'] for r in rows),9640)
        self.assertEqual(sum(r['delta']['addedPoured'] for r in rows),18)
        self.assertEqual(sum(r['links']['padPrimitiveLinks'] for r in rows),244)
        self.assertEqual(sum(r['crossCheck']['symbols'] for r in rows if r['crossCheck']!='NOT_RUN'),49)

    def test_changed_doc(self):
        with self.assertRaisesRegex(ValueError,'DOCUMENT_SET'):
            compare_records(original/'projects/CP87_ADC6.epro2',ret/'ADC4/current.epro2',4)
        changed = self.d/'corrupt.epro2'
        with zipfile.ZipFile(ret/'ADC6/current.epro2') as source, zipfile.ZipFile(changed,'x') as z:
            for path in source.namelist():
                data = source.read(path)
                if path.endswith('.epru'):
                    data = data.replace(b'Stage7_ADC_U5',b'BadName_ADC_U5')
                z.writestr(path,data)
        with self.assertRaisesRegex(ValueError,'DELETED_OR_CHANGED_RECORD'):
            compare_records(original/'projects/CP87_ADC6.epro2',changed,5)
        doc = docs(ret/'ADC6/current.epro2')
        p = pcb_of(doc)
        for i,(kind,k,v) in enumerate(p):
            if kind=='PAD_NET':
                key = json.loads(k)
                key[-1] = 'absent'
                p[i] = (kind,json.dumps(key),v)
                break
        with self.assertRaisesRegex(ValueError,'PAD_PRIMITIVE_ID'):
            audit_links(doc)

    def test_pair_real_controls(self):
        for n in ('BUS4','BUS6','ADC4'):
            reference = read(kit/'registry.json')['cases'][n]
            board = read(kit/'proof'/n/'routes.json')['board']
            # Real positive controls under their own reference only.
            control = dict(bindings=reference['bindings'],board=board,
                           projectHash=reference['projectHash'],pastBills=[])
            self.assertEqual(inspect_pair(ret/n,control)['issues'],[])
            other = inspect_pair(ret/n,self.spec)
            self.assertIn('PROJECT_ID_MISMATCH',str(other['issues']))
            self.assertEqual(len(other['issues']),2)
        self.assertIn('SAME_BYTES_AS_PRIOR_BOM',str(other['issues']))
        wrong = inspect_pair(first/'ADC6',self.spec)
        self.assertIn('NEED_SCH_PAGE',str(wrong['issues']))
        self.assertIn('BOM_FLAGS',str(wrong['issues']))
        self.assertEqual(len(inspect_pair(ret/'ADC6',self.spec)['issues']),2)

    def test_wrong_pin_and_channel(self):
        n = 'ADC4'
        reference = read(kit/'registry.json')['cases'][n]
        spec = dict(bindings=reference['bindings'],board=read(kit/'proof'/n/'routes.json')['board'],
                    projectHash=reference['projectHash'],pastBills=[])
        for op,code in [('channel','SOURCE_DRIFT'),('pin','PIN_NET')]:
            data = read(ret/n/'schematic.enet')
            v = next(iter(data['components'].values()))
            if op=='channel':
                v['props']['Channel ID'] = 'wrong'
            else:
                next(iter(v['pinInfoMap'].values()))['net'] = 'wrong'
            (self.d/'schematic.enet').write_text(json.dumps(data))
            self.assertIn(code,str(inspect_pair(self.d,spec)['issues']))

    def test_pack_stop_partial_and_replay(self):
        for mode in ('stop','one','both'):
            root = self.d/mode
            shutil.copytree(follow,root)
            def command(code,*args):
                r = subprocess.run([sys.executable,'-B',*args],cwd=root,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr)
            command(0,'check_files.py')
            script = 'scripts/stage87r2/finish.py'
            command(1,script)
            (root/'ADC6/01_review.txt').write_text('Test only')
            (root/'ADC6/unrelated.txt').write_text('excluded')
            files = FILES[:('stop','one','both').index(mode)]
            for f in files:
                shutil.copyfile(ret/'ADC4'/f,root/'ADC6'/f)
            command(2,script,'--check')
            command(2,script)
            command(1,script)
            with zipfile.ZipFile(root/'Muse_return_S87_R2.zip') as z:
                self.assertEqual(len(z.namelist()),2+len(files))
                self.assertIsNone(z.testzip())
                z.extractall(root)
            out = root/'return87r2'
            result = join(kit,ret,follow,out)
            self.assertEqual(result['content'],'BLOCKED')
            self.assertIs(result['release'],False)
            (out/'check.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'R2_REPLAY'):
                join(kit,ret,follow,out)


if __name__=='__main__':
    unittest.main(verbosity=2)
