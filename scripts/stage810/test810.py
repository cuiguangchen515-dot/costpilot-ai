"""Use old web records only as labelled regression controls, never as new evidence."""
from pathlib import Path
import tempfile, unittest, sys, shutil, subprocess, json, zipfile
from unittest.mock import patch
import web810 as web

kit,history=map(Path,sys.argv[1:3])
del sys.argv[1:3]
old=history/'Muse_S86'
oldret=history/'Muse_return_S86/return86'
first=history/'Muse_return_S87/return87'
r1=history/'Muse_return_S87_R1/return87r1'


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work=Path(self.tmp.name)

    def test_originals(self):
        stats=[]
        for n in web.NAMES:
            cfg,row,d,src=web.baseline(kit,n)
            stats.append(row['geometry'])
            with self.assertRaisesRegex(ValueError,'INPUT_AS_EXPORT'):
                web.snapshot(src,src,d,row,False)
            with self.assertRaisesRegex(ValueError,'WRONG_PROJECT_TITLE'):
                web.snapshot((oldret/n/'before.epro2') if n.startswith('NODE') else (r1/n/'current.epro2'),src,d,row,False)
            net=(oldret if n.startswith('NODE') else r1)/n/'schematic.enet'
            with self.assertRaisesRegex(ValueError,'OLD_PROJECT_ID'):
                web.validate_net(net,row,d,cfg['oldProjects'],{})
        self.assertEqual([sum(r[k] for r in stats) for k in ('parts','pins','segments','vias')],[108,382,771,248])

    def test_historical_pair(self):
        for n in ('NODE4','NODE6'):
            cfg=web.read(old/'registry.json')
            row=cfg['cases'][n]
            d=web.read(old/'proof'/n/'routes.json')
            f=oldret/n
            actual=web.title(f/'before.epro2')
            src=self.work/(actual+'.epro2')
            shutil.copyfile(old/'projects'/('CP86_'+n+'.epro2'),src)
            row['sha']=web.sha(src)
            with patch.object(web,'baseline',return_value=(cfg,row,d,src)):
                self.assertEqual(web.evaluate(kit,oldret,n,True)['decision'],'BEFORE_CAPTURED')
                out=web.evaluate(kit,oldret,n)
                self.assertEqual(out['issues'],[])
                self.assertEqual(out['decision'],web.PASS)
                self.assertEqual(out['cross']['nativeChannels'],42)
                self.assertEqual(out['after']['displayDefaults'],29 if n=='NODE4' else 0)
                self.assertEqual(out['nativeDRC'],'UNKNOWN')
                self.assertFalse(out['release'])
                with self.assertRaisesRegex(ValueError,'STALE_FILL'):
                    web.snapshot(f/'after.epro2',src,d,row,False)
                with self.assertRaisesRegex(ValueError,'FILL'):
                    web.snapshot(f/'before.epro2',src,d,row,True)

    def test_wrong_sources(self):
        cfg,row,d,src=web.baseline(kit,'BUS4')
        wrong=first/'BUS4'
        with self.assertRaisesRegex(ValueError,'GERBER_INSTEAD'):
            web.snapshot(wrong/'before_gerber.zip',src,d,row,False)
        with self.assertRaisesRegex(ValueError,'NEED_SCH_PAGE'):
            web.validate_net(wrong/'schematic.enet',row,d,[],{})
        report={}
        with self.assertRaisesRegex(ValueError,'BOM_FLAGS'):
            web.validate_bom(wrong/'bom.xlsx',row,d,report)
        self.assertEqual(report['blankFlags']['Convert to PCB'],12)
        self.assertEqual(web.validate_bom(r1/'BUS4/bom.xlsx',row,d,{})['components'],12)
        p=r1/'BUS4/schematic.enet'
        self.assertEqual(web.validate_net(p,row,d,[],{})['pins'],49)
        for k,reason in [('Channel ID','BINDING'),('Symbol','BINDING'),('pin','SCH_NET')]:
            data=web.read(p)
            a=next(iter(data['components'].values()))
            if k=='pin':
                next(iter(a['pinInfoMap'].values()))['net']='wrong'
            else:
                a['props'][k]='wrong'
            file=self.work/'changed.enet'
            file.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,reason):
                web.validate_net(file,row,d,[],{})

    def test_duplicate_project(self):
        with patch.object(web,'evaluate',side_effect=lambda *a:dict(projectHash='same',issues=[],decision=web.PASS)):
            result=web.batch(kit,self.work)
            self.assertTrue(all('REUSED_PROJECT_ID' in g['issues'] and g['decision']=='BLOCKED'
                                for g in result['groups'].values()))

    def test_packaged_cli(self):
        temp=self.work/'kit'
        shutil.copytree(kit,temp)
        def run(*args,code):
            proc=subprocess.run([sys.executable,'-B','scripts/stage810/web810.py',*args],
                               cwd=temp,capture_output=True,text=True)
            self.assertEqual(proc.returncode,code,proc.stderr)
            return proc.stdout
        run('start',code=0)
        run('start',code=2)
        ret=temp/'return810'
        (ret/'01_review.txt').write_text('Test only. NOT_RUN')
        (ret/'extra.txt').write_text('ignored')
        self.assertIn('MISSING',run('before','BUS4',code=2))
        shutil.copyfile(first/'BUS4/before_gerber.zip',ret/'BUS4/before.epro2')
        self.assertIn('GERBER_INSTEAD',run('before','BUS4',code=2))
        self.assertIn('BLOCKED',run('check','BUS4',code=2))
        run('pack',code=2)
        run('pack',code=2)
        with zipfile.ZipFile(temp/'Muse_return_S810.zip') as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()),3)
            self.assertFalse(json.loads(z.read('return810/check.json'))['release'])


if __name__=='__main__':
    unittest.main(verbosity=2)
