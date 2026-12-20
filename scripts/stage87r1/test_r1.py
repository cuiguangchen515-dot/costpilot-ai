"""Regression using real archived inputs, no network. Run test_r1.py EVIDENCE_FOLDER."""
import sys, json, zipfile, tempfile, shutil, subprocess, unittest, re
from pathlib import Path
from current import group, batch, MATCH, read, fingerprint, title, CASES
from cam87 import review, audit_cam

evidence = Path(sys.argv.pop(1)).resolve()
work = tempfile.TemporaryDirectory()
base = Path(work.name)


def unpack(name, target):
    with zipfile.ZipFile(evidence/(name+'.zip')) as z:
        if z.testzip() is not None:
            raise ValueError('CRC')
        z.extractall(target)


def setUpModule():
    for ver in ('86', '87'):
        unpack('Muse_S'+ver, base/ver)
        unpack('Muse_return_S'+ver, base)
    unpack('Muse_S87_R1', base/'kit')


class Regression(unittest.TestCase):
    def test_recorded(self):
        r = review(base/'87', base/'return87')
        for k, expected in [('pcbChannels', 74), ('blankConvertToPCB', 74), ('pinNets', 244)]:
            self.assertEqual(sum(x[k] for x in r.values()), expected)
        for phase in ('before', 'after'):
            self.assertEqual(sum(sum(x[phase]['tracks']) for x in r.values()), 430)
            self.assertEqual(sum(x[phase]['vias'] for x in r.values()), 130)
        res = batch(base/'kit', base/'return87', CASES)
        for v in res['groups'].values():
            self.assertEqual(v['decision'], 'BLOCKED')
            self.assertEqual(len(v['issues']), 3)
            self.assertIn('PCB_LIKE', v['issues'][1])
            self.assertTrue(v['sameRecordedProjectId'])
            self.assertEqual(v['Convert to PCB']['blank'], v['enetProfile']['components'])

    def test_archived_positive_and_changes(self):
        for n in ('NODE4','NODE6'):
            origin = base/'return86'/n
            entry = read(base/'86'/'registry.json')['cases'][n]
            entry.update(expectedTitle=title(origin/'after.epro2'), projectHash=fingerprint(origin/'schematic.enet'))
            f = base/('tmp'+n)
            f.mkdir()
            for filename in ('after.epro2','bom.xlsx','schematic.enet'):
                shutil.copyfile(origin/filename, f/filename.replace('after','current'))
            def run(**kw):
                return group(base/'86', f, n, dict(entry, **kw))
            r = run()
            self.assertEqual((r['decision'], r['originalGate'], r['release']), (MATCH, 'BLOCKED', False))
            self.assertEqual(r['crossCheck']['nativeChannels'], 42)
            self.assertIn('PROJECT_ID_MISMATCH', str(run(projectHash='0'*64)['issues']))
            self.assertIn('WRONG_TITLE', str(run(expectedTitle='OTHER')['issues']))
            net = f/'schematic.enet'
            data = read(net)
            v = next(iter(data['components'].values()))
            v['props']['Channel ID'] = 'bad'
            net.write_text(json.dumps(data))
            self.assertIn('SOURCE_DRIFT', str(run()['issues']))
            data = read(origin/'schematic.enet')
            next(iter(next(iter(data['components'].values()))['pinInfoMap'].values()))['net'] = 'bad'
            net.write_text(json.dumps(data))
            self.assertIn('SCH_PIN_NET', str(run()['issues']))
            shutil.copyfile(origin/'schematic.enet', net)
            shutil.copyfile(origin/'before.epro2', f/'current.epro2')
            self.assertIn('FILL', str(run()['issues']))

    def test_cam_mutations(self):
        d = read(base/'87/proof/BUS4/routes.json')
        file = base/'return87/BUS4/after_gerber.zip'
        with zipfile.ZipFile(file) as z:
            files = {p:z.read(p) for p in z.namelist()}
        for name, err in [('FlyingProbeTesting.json','PROBE_NET'), ('Gerber_TopLayer.GTL','COPPER_LINES'),
                          ('Drill_PTH_Through.DRL','DRILL_XY')]:
            dst = base/'test.zip'
            value = files[name].decode()
            if err == 'PROBE_NET':
                data = json.loads(value)
                a = data['pins']
                a['rows'][0][a['fields'].index('NET_NAME')] = 'bad'
                value = json.dumps(data)
            elif err == 'COPPER_LINES':
                a, b = value.split('G04 Track Start*')
                value = a+'G04 Track Start*'+re.sub(r'X-?\d+Y','X11111Y',b,count=1)
            else:
                value = re.sub(r'^X-?[\d.]+Y', 'X0.00000Y', value, count=1, flags=re.M)
            with zipfile.ZipFile(dst, 'w') as z:
                for p, data in files.items():
                    z.writestr(p, value.encode() if p==name else data)
            with self.assertRaisesRegex(ValueError, err):
                audit_cam(dst, d, 'after')

    def test_packaged_cli(self):
        pkg = base/'kit'
        def run(script, *args, code=0):
            r = subprocess.run([sys.executable, '-B', script+'.py', *args], cwd=pkg, capture_output=True)
            self.assertEqual(r.returncode, code, r.stderr)
            return r.stdout
        self.assertIn(b'MATCH', run('check_files'))
        p = 'scripts/stage87r1/'
        run(p+'prepare')
        ret = base/'return87r1'
        blank = json.loads(run(p+'current',ret,code=2))
        self.assertTrue(all(len(g['issues'])==3 for g in blank['groups'].values()))
        for n in CASES:
            f = base/'return87'/n
            shutil.copyfile(f/'after_gerber.zip',ret/n/'current.epro2')
            for name in ('schematic.enet','bom.xlsx'):
                shutil.copyfile(f/name,ret/n/name)
            single = json.loads(run(p+'current',ret,n,code=2))
            self.assertIn('GERBER_INSTEAD_OF_PROJECT', str(single['groups'][n]['issues']))
        (ret/'check.json').write_bytes(run(p+'current',ret,code=2))
        run(p+'collect',ret)
        run(p+'collect',ret,code=1)
        run(p+'prepare',code=1)
        with zipfile.ZipFile(base/'Muse_return_S87_R1.zip') as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()),14)


if __name__ == '__main__':
    unittest.main(verbosity=2)
