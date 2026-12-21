import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
import test_repour99
import reopen99


class Reopen(unittest.TestCase):
    def setUp(self):
        self.fixture=test_repour99.Repour()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.mode='clean'
        self.phase=0
        timer=patch('reopen99.sleep')
        timer.start()
        self.addCleanup(timer.stop)
        self.mode=''
        self.scripts=[]

    def pause(self,prompt):
        self.phase+=1

    def request(self,exe,args):
        if args[0]!='invoke':
            return self.fixture.request(exe,args)
        script=Path(args[args.index('--code-file')+1])
        self.scripts.append(script.name)
        if script.name=='tabs99.js':
            items=[dict(documentType=1,tabId='schematic',title='hidden')]
            if self.phase!=1 or self.mode=='open' or (self.mode=='late' and self.scripts.count('tabs99.js')==2):
                items.append(dict(documentType=3,tabId='tab'))
            if self.phase==1 and self.mode=='second':
                items.append(dict(documentType=3,tabId='other'))
            tree=dict(children=[dict(tabs=items)])
            if self.mode=='bad': tree={}
            if self.mode=='empty': tree=dict(tabs=[])
            data=dict(js=script.read_text(),args=json.loads(args[args.index('--args')+1]),
                      uuid='q' if self.mode=='foreign' and self.phase==1 else 'p',tree=tree)
            js="""const v=JSON.parse(require('fs').readFileSync(0,'utf8'));
            const api={dmt_Project:{getCurrentProjectInfo:async()=>({uuid:v.uuid,name:'CP99_R4_BUS6'})},
                       dmt_EditorControl:{getSplitScreenTree:async()=>v.tree}};
            new (Object.getPrototypeOf(async()=>{}).constructor)('eda','__CLI__',v.js)(api,{args:v.args})
              .then(r=>console.log(JSON.stringify(r)))"""
            return json.loads(subprocess.check_output(['node','-e',js],input=json.dumps(data).encode(),timeout=10))
        if script.name!='read99r4.js':
            raise AssertionError('Unknown invocation')
        if self.phase==2:
            self.fixture.mode={'missing':'noFills','later':'later','drift':'drift'}.get(self.mode,self.fixture.mode)
        out=self.fixture.request(exe,args)
        if self.phase==2 and self.mode=='different':
            out['key']=json.dumps(['other',test_repour99.r4.UID,'tab'])
        return out

    def case(self,mode='',fixture='clean'):
        self.mode=mode
        self.fixture.mode=fixture
        result=reopen99.run(self.fixture.exe,self.request,self.pause)
        self.assertFalse(result['release'])
        self.assertEqual(self.fixture.writes,0)
        self.assertEqual(result['repour'],'NOT_RUN')
        self.assertNotIn('hidden',json.dumps(result))
        self.assertNotIn('repour99.js',self.scripts)
        self.assertNotIn(test_repour99.r4.UID,json.dumps(result))
        if mode not in ('','late') or fixture!='clean':
            self.assertEqual(result['status'],'BLOCKED')
        return result

    def test_clean_reused_tab(self):
        d=self.case()
        self.assertEqual(d['status'],'REOPEN_DRC_CLEAN')
        self.assertTrue(d['closedObserved'] and d['reopenedObserved'])
        self.assertFalse(d['tabChanged'])
        self.assertEqual(d['folder'],'NOT_RUN')
        self.assertEqual(self.fixture.reads,3)

    def test_still_open(self):
        r=self.case('open')
        self.assertEqual(r['reason'],'PCB_STILL_OPEN')
        self.assertEqual(r['closureDetail'],'PREVIOUS_TAB_PRESENT')
        self.assertEqual(len(r['tabSamples']['closedObserved']),5)

    def test_delayed_tab_refresh(self):
        r=self.case('late')
        self.assertEqual(r['status'],'REOPEN_DRC_CLEAN')
        self.assertEqual([x['pcbTabs'] for x in r['tabSamples']['closedObserved']],[1,0])

    def test_other_tab_open(self):
        self.assertEqual(self.case('second')['closureDetail'],'OTHER_PCB_PRESENT')

    def test_tree_unavailable(self):
        self.assertEqual(self.case('bad')['reason'],'TAB_API_UNAVAILABLE')

    def test_tree_empty(self):
        self.assertEqual(self.case('empty')['reason'],'KEEP_SCHEMATIC_OPEN')

    def test_other_project_closed(self):
        self.assertEqual(self.case('foreign')['reason'],'PROJECT_CHANGED')

    def test_other_project_reopened(self):
        self.assertEqual(self.case('different')['reason'],'PROJECT_CHANGED')

    def test_initial_dirty(self):
        self.assertEqual(self.case(fixture='dirty')['reason'],'INITIAL_DRC_NOT_CLEAN')
        self.assertEqual(self.phase,0)

    def test_fill_missing(self):
        self.assertEqual(self.case('missing')['reason'],'REOPEN_FILL_CHANGED')

    def test_late_fail(self):
        self.assertEqual(self.case('later')['reason'],'REOPEN_DRC_NOT_CLEAN')

    def test_reopen_drift(self):
        self.assertEqual(self.case('drift')['reason'],'LIVE_DIFF')
