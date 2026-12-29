import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import desktop98 as d
import folder98 as f
from desktop_cases import synthetic
import core_tools as c


class Desktop(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.exe=self.root/'lceda-pro'
        self.exe.touch()
        self.ref=c.HERE/'templates/CP73_RC_NATIVE.epro2'
        self.idx=synthetic(self.ref,self.root)
        self.pcb=self.root/'pcb/A.epcb2'
        self.data=f.scan(self.idx)
        self.calls=[]
        self.answer=dict(state='READ',refs=list(self.data['signature']['parts']),
                         nets=list(self.data['signature']['nets']),tracks=13,vias=4)
        self.sessions=[dict(path=str(self.idx),sessionId='private-session',status='alive')]
        self.doctor=dict(connected=True,versionMatch=True,endpoint='private_endpoint')

    def fake(self,cmd,**kw):
        self.assertFalse(kw['shell'])
        self.calls.append(cmd[1])
        value={'doctor':self.doctor,'doc':dict(methods=[dict(name='getCurrentProjectInfo')],callPath='dmt_Project'),
               'session':self.sessions,'invoke':self.answer}[cmd[1]]
        return SimpleNamespace(returncode=0,stdout=json.dumps(dict(ok=True,value=value,logs=['private'])).encode())

    def live(self):
        return d.report('live',self.idx,self.ref,self.exe,'auto',self.fake)

    def test_offline(self):
        self.assertEqual(d.report('read',self.idx,self.ref)['status'],'PCB_FIELDS_MATCH')
        self.assertEqual(d.report('read',self.idx)['live'],'NOT_RUN')

    def test_registered_only(self):
        self.assertEqual(d.report('probe',exe=self.exe,runner=self.fake)['status'],'CLI_CONNECTED_ONLY')
        self.assertEqual(self.calls,['doctor','doc'])

    def test_read_and_redaction(self):
        result=self.live()
        self.assertEqual(result['status'],'LIVE_PCB_SUMMARY_MATCH')
        self.assertEqual(self.calls,['doctor','doc','session','invoke'])
        for private in ['private',str(self.root),self.data['uid'],'R1','GND']:
            self.assertNotIn(private,json.dumps(result))
        self.assertFalse(result['release'])
        self.assertEqual(result['nativeDRC'],'NOT_RUN')

    def test_no_cli(self):
        with patch.object(d,'discover',return_value=None):
            self.assertEqual(d.report('probe')['status'],'CLI_NOT_FOUND')

    def test_disconnected(self):
        self.doctor['connected']=False
        self.assertEqual(self.live()['status'],'NO_EDITOR')
        self.assertEqual(self.calls,['doctor'])

    def test_version(self):
        self.doctor['versionMatch']=None
        self.assertEqual(self.live()['reason'],'VERSION_UNCONFIRMED')

    def test_no_session_or_ambiguous(self):
        self.sessions*=2
        self.assertEqual(self.live()['reason'],'SESSION_NOT_UNIQUE')
        self.sessions=[]
        self.assertEqual(self.live()['reason'],'SESSION_NOT_UNIQUE')
        self.assertNotIn('invoke',self.calls)

    def test_live_drift(self):
        for key,value in [('refs',['R1']*4),('tracks',False),('vias',999),('nets',['GND']),('state','CHANGED_FOCUS')]:
            with patch.dict(self.answer,{key:value}):
                self.assertEqual(self.live()['status'],'BLOCKED')

    def test_bad_ok(self):
        r=d.report('probe',exe=self.exe,runner=lambda *a,**kw:SimpleNamespace(returncode=0,stdout=b'{"ok":false}'))
        self.assertEqual(r['reason'],'CLI_REPLY')

    def test_timeout(self):
        def timeout(*a,**kw):raise subprocess.TimeoutExpired('private cmd',35)
        r=d.report('probe',exe=self.exe,runner=timeout)
        self.assertEqual(r['reason'],'TimeoutExpired')
        self.assertNotIn('private',str(r))

    def test_project_changed(self):
        def runner(cmd,**kw):
            if cmd[1]=='invoke':self.idx.write_bytes(self.idx.read_bytes()+b' ')
            return self.fake(cmd,**kw)
        r=d.report('live',self.idx,self.ref,self.exe,'auto',runner)
        self.assertEqual(r['reason'],'SNAPSHOT_CHANGED')
        self.assertEqual(r['live'],'NOT_RUN')

    def test_wiring_drift(self):
        lines=self.pcb.read_text().splitlines()
        for i,l in enumerate(lines):
            h,b=l.split('||',1)
            if json.loads(h)['type']=='PAD_NET':
                v=json.loads(b[:-1])
                v['padNet']='GND' if v['padNet']!='GND' else 'OUT'
                lines[i]=h+'||'+json.dumps(v)+'|'
                break
        self.pcb.write_text('\n'.join(lines))
        self.assertEqual(self.live()['reason'],'DIFF_PADS')
        self.assertNotIn('invoke',self.calls)

    def test_missing_channel(self):
        self.pcb.write_bytes(self.pcb.read_bytes().replace(b'Channel ID',b'Unknown',1))
        self.assertEqual(self.live()['reason'],'CHANNELS')

    def test_orphan_file(self):
        self.pcb.with_name('old.epcb2').write_bytes(self.pcb.read_bytes())
        self.assertEqual(self.live()['reason'],'FILE_SET')

    def test_empty_board(self):
        self.pcb.write_text('\n'.join(s for s in self.pcb.read_text().splitlines()
                                      if json.loads(s.split('||',1)[0])['type'] in ['DOCHEAD','META']))
        self.assertEqual(d.report('read',self.idx)['status'],'SCHEMATIC_ONLY')
        self.assertEqual(self.live()['reason'],'NO_PCB')

    def test_invalid_data(self):
        for data in [b'{}',b'{"format":"folder","format":"x"}',b'not JSON']:
            self.idx.write_bytes(data)
            self.assertEqual(d.report('read',self.idx)['status'],'BLOCKED')

    def test_script_contract_in_node(self):
        # Execute the exact fixed JS against a local API double. No CLI or real project.
        js="""const AsyncFunction = Object.getPrototypeOf(async()=>{}).constructor;
const fn = new AsyncFunction('eda','__CLI__',JSON.parse(require('fs').readFileSync(0,'utf8')));
let doc={uuid:'A',documentType:3,parentProjectUuid:'B',tabId:'C'};
let eda={dmt_SelectControl:{getCurrentDocumentInfo:async()=>doc},
dmt_Project:{getCurrentProjectInfo:async()=>({uuid:'B'})},
pcb_PrimitiveComponent:{getAll:async()=>[{getState_Designator:()=> 'R1'}]},
pcb_Net:{getAllNetsName:async()=>['OUT']},pcb_PrimitiveLine:{getAll:async()=>[{}]},
pcb_PrimitiveVia:{getAll:async()=>[]}};
(async()=>{
 const options={args:{pcb:'A'}};
 const first=await fn(eda,options);
 const wrong=await fn(eda,{args:{pcb:'other'}});
 eda.pcb_PrimitiveVia.getAll=async()=>{doc.tabId='D';return []};
 console.log(JSON.stringify([first,wrong,await fn(eda,options)]));
})();"""
        raw=subprocess.check_output(['node','-e',js],input=json.dumps(d.READ_PCB).encode(),timeout=15)
        a,b,c1=json.loads(raw)
        self.assertEqual(a,dict(state='READ',refs=['R1'],nets=['OUT'],tracks=1,vias=0))
        self.assertEqual((b['state'],c1['state']),('WRONG_DOCUMENT','CHANGED_FOCUS'))
