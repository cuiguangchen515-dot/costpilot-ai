"""Offline tests only. No editor, network or personal data needed."""
import json, subprocess, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import probe as p

class Probe(unittest.TestCase):
    def setUp(self):
        self.d=dict(connected=True, versionMatch=True, endpoint='PRIVATE')
        self.s=[dict(title='CP98_BUS6 | editor',sessionId='PRIVATE',status='alive',headless=False)]
        self.r=dict(p.EXPECTED,state='READ')
        self.calls=[]
    def run_probe(self):
        def fake(exe,args):
            self.calls.append(args[0])
            return dict(doctor=self.d,session=self.s,invoke=self.r)[args[0]]
        return p.run(lambda:'PRIVATE',fake)
    def test_match(self):
        self.assertEqual(self.run_probe()['status'],'CLI_BUS6_SUMMARY_MATCH')
        self.assertEqual(self.calls,['doctor','session','invoke'])
    def test_doctor(self):
        self.d['connected']=False
        self.assertEqual(self.run_probe()['reason'],'NO_CONNECTION')
        self.assertEqual(self.calls,['doctor'])
    def test_versions(self):
        self.d['versionMatch']=False
        self.assertEqual(self.run_probe()['reason'],'VERSION_MISMATCH')
        self.d['versionMatch']=None
        self.assertEqual(self.run_probe()['reason'],'VERSION_UNCONFIRMED')
    def test_ambiguous(self):
        self.s*=2
        self.assertEqual(self.run_probe()['reason'],'AMBIGUOUS_SESSION')
        self.assertNotIn('invoke',self.calls)
    def test_wrong_path(self):
        self.s[0]['path']=r'C:\PRIVATE\Other.eprj3'
        self.assertEqual(self.run_probe()['reason'],'TARGET_UNCONFIRMED')
    def test_generic(self):
        self.s[0]['title']='editor'
        self.r=dict(state='WRONG_PROJECT')
        self.assertEqual(self.run_probe()['reason'],'WRONG_PROJECT')
    def test_hidden(self):
        self.s[0]['headless']=True
        self.assertEqual(self.run_probe()['reason'],'NO_VISIBLE_SESSION')
    def test_bad_session(self):
        self.s[0]['sessionId']='--PRIVATE'
        self.assertEqual(self.run_probe()['reason'],'SESSION_ID')
    def test_field_diffs(self):
        for k in p.EXPECTED:
            self.r=dict(p.EXPECTED,state='READ')
            self.r[k]=['PRIVATE'] if k in ['refs','nets'] else 0
            r=self.run_probe()
            self.assertEqual(r['reason'],'SUMMARY_DIFF')
            self.assertFalse(r['checks'][k])
    def test_pack(self):
        self.r['refs']=['PRIVATE']
        with tempfile.TemporaryDirectory() as t:
            with zipfile.ZipFile(p.pack(self.run_probe(),Path(t))) as z:
                self.assertEqual(sorted(z.namelist()),['SHA256SUMS.txt','report.json'])
                data=z.read('report.json')
                self.assertNotIn(b'PRIVATE',data)
                self.assertFalse(json.loads(data)['release'])
    def test_errors(self):
        for stdout in [b'',b'not-json',b'{"ok":false,"error":{"code":"PRIVATE"}}']:
            with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,stdout)):
                r=p.run(lambda:'PRIVATE')
                self.assertNotIn('PRIVATE',json.dumps(r))
                self.assertEqual(r['status'],'BLOCKED')
    def test_js(self):
        harness="""
const run = new (Object.getPrototypeOf(async function(){}).constructor)('eda',require('fs').readFileSync('read.js','utf8'));
const a=require('assert').strict;
(async()=>{
let tab=0, calls=0, mode='';
const eda={
 dmt_SelectControl:{getCurrentDocumentInfo:()=>({uuid:'board',parentProjectUuid:'proj',
   tabId:mode==='changed'?String(++tab):'1',documentType:mode==='sch'?1:3})},
 dmt_Project:{getCurrentProjectInfo:()=>({uuid:'proj',friendlyName:mode==='wrong'?'CP98_BUS6_copy':'CP98_BUS6'})},
 pcb_PrimitiveComponent:{getAll:()=>{calls++;return [{getState_Designator:()=> 'U2'}]}},
 pcb_Net:{getAllNetsName:()=>['GND']},pcb_PrimitiveLine:{getAll:()=>[1,2]},pcb_PrimitiveVia:{getAll:()=>[]}};
mode='wrong';a.equal((await run(eda)).state,'WRONG_PROJECT');
mode='sch';a.equal((await run(eda)).state,'NOT_PCB');a.equal(calls,0);
mode='changed';a.equal((await run(eda)).state,'FOCUS_CHANGED');
mode='ok';a.deepEqual(await run(eda),{state:'READ',refs:['U2'],nets:['GND'],tracks:2,vias:0});
delete eda.pcb_Net;a.deepEqual(await run(eda),{state:'API_ERROR',step:'NETS'});
})().catch(e=>{console.error(e);process.exitCode=1})
"""
        subprocess.run(['node','-e',harness],cwd=p.ROOT,check=True,timeout=10)
if __name__=='__main__':
    unittest.main()
