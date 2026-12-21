import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from desktop_cases import synthetic
import native99 as n


def fixture(case, root):
    idx = synthetic(n.ROOT/'refs99'/('CP98_'+case+'.epro2'), root)
    d = json.loads(idx.read_bytes())
    p = d['profile']
    next(iter(p['schematics'].values()))['board'] = next(iter(p['boards']))
    idx.write_text(json.dumps(d), encoding='utf8')
    return idx


class Native99(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = self.root/'lceda-pro.exe'
        self.exe.touch()
        self.rows = n.project(n.reference('BUS6'))
        self.sessions = [dict(sessionId='private-id', status='alive', headless=False, title='CP98_BUS6 | EDA')]
        self.mode = 'read'
        self.commands = []

    def mock(self, mode):
        p = subprocess.run(['node',str(Path(__file__).with_name('native99_mock.cjs'))],
                           input=json.dumps(dict(sample=self.rows,mode=mode)).encode(),
                           check=True,capture_output=True,timeout=10)
        return json.loads(p.stdout)

    def call(self, exe, cmd):
        self.commands.append(cmd[0])
        if cmd[0]=='doctor':
            return dict(connected=True, versionMatch=True)
        if cmd[0]=='session':
            return self.sessions
        self.assertEqual(cmd[:4], ['invoke','--session','private-id','--code-file'])
        opts=json.loads(cmd[cmd.index('--args')+1])
        self.assertEqual(opts['name'],'CP98_BUS6')
        mode = self.mode if opts['drc'] else 'read'
        v = self.mock(mode)
        if mode in ('read','pass'):
            self.assertEqual(v['checks'], 0 if mode=='read' else 2)
        if mode=='drift':
            v['result']['after']['vias'][0][1]+=0.01
        return v['result']

    def live(self, **kw):
        return n.audit('BUS6',exe=self.exe,request=self.call,**kw)

    def test_references(self):
        for case, counts in [('RC',[4,8,3,13,4]),('BUS4',[12,49,9,113,33]),('BUS6',[12,49,9,107,38])]:
            self.assertEqual([len(a) for a in n.project(n.reference(case)).values()],counts)
            with tempfile.TemporaryDirectory() as t:
                report=n.audit(case,fixture(case,Path(t)))
                self.assertEqual(report['status'],'FOLDER_FIELDS_MATCH',report)
                self.assertEqual(report['live'],'NOT_RUN')

    def test_same_count_changes(self):
        baseline=n.fields(self.rows)
        for field,col,val in [('parts',2,42),('parts',4,90),('pads',2,'SCL'),('tracks',1,2),
                              ('tracks',2,15),('tracks',6,5),('vias',1,42),('vias',3,15),
                              ('vias',4,45),('vias',0,'GND')]:
            with self.subTest(field=field,col=col):
                altered=copy.deepcopy(self.rows)
                altered[field][0][col]=val
                self.assertEqual(n.delta(baseline,n.fields(altered)),{field:dict(missing=1,extra=1)})

    def test_multiplicity(self):
        modified=copy.deepcopy(self.rows)
        modified['tracks'][1]=modified['tracks'][0]
        self.assertIn('tracks',n.delta(n.fields(self.rows),n.fields(modified)))

    def test_shape(self):
        for k,i,v in [('pads',2,None),('tracks',1,True),('vias',2,float('inf')),('parts',3,False)]:
            data=copy.deepcopy(self.rows)
            data[k][0][i]=v
            with self.assertRaises(n.Stop):
                n.fields(data)
        self.rows['pads'][1]=self.rows['pads'][0]
        with self.assertRaises(n.Stop):
            n.fields(self.rows)

    def test_reversal(self):
        orig=n.fields(self.rows)
        for row in self.rows['tracks']:
            row[2:6]=row[4:6]+row[2:4]
        self.rows['pads'].reverse()
        self.assertEqual(orig,n.fields(self.rows))

    def test_live_mock(self):
        r=self.live()
        self.assertEqual(r['status'],'LIVE_FIELDS_MATCH',r)
        self.assertEqual(r['nativeDRC'],'NOT_RUN')
        self.assertFalse(r['release'])
        for private in ('private-id','GND','VCC',str(self.root)):
            self.assertNotIn(private,json.dumps(r))

    def test_gates(self):
        for mode,expected in [('pass','PASS'),('fail','FAIL'),('groups','CONFLICT'),
                              ('shape','UNCONFIRMED'),('throw','UNCONFIRMED'),('drift','UNCONFIRMED')]:
            self.mode=mode
            r=self.live(drc=True)
            self.assertEqual(r['nativeDRC'],expected,r)
            self.assertEqual(r['status']=='BLOCKED',mode!='pass')
            self.assertNotIn('private',json.dumps(r))

    def test_session(self):
        self.sessions*=2
        self.assertEqual(self.live()['reason'],'SESSION_NOT_UNIQUE')
        self.assertNotIn('invoke',self.commands)

    def test_wrong_eda(self):
        for mode,state in [('focus','FOCUS_CHANGED'),('owner','PAD_OWNER'),('wrong','WRONG_DOCUMENT')]:
            self.assertEqual(self.mock(mode)['result']['state'],state)

    def test_no_drc_on_mismatch(self):
        self.rows['pads'][0][2]='GND'
        r=self.live(drc=True)
        self.assertEqual(r['reason'],'LIVE_DIFF')
        self.assertEqual(self.commands.count('invoke'),1)
        self.assertEqual(r['nativeDRC'],'NOT_RUN')

    def test_change_during_read(self):
        idx=fixture('BUS6',self.root)
        self.sessions[0]['path']=str(idx)
        orig=self.call
        def mutate(exe,cmd):
            result=orig(exe,cmd)
            if cmd[0]=='invoke':
                with idx.open('a') as fp:
                    fp.write(' ')
            return result
        self.assertEqual(n.audit('BUS6',idx,exe=self.exe,request=mutate)['reason'],'SNAPSHOT_CHANGED')

    def test_bad_index(self):
        idx=fixture('BUS6',self.root)
        d=json.loads(idx.read_bytes())
        next(iter(d['profile']['schematics'].values()))['board']='wrong'
        idx.write_text(json.dumps(d),encoding='utf8')
        self.assertEqual(n.audit('BUS6',idx)['reason'],'SCHEMATIC_BOARD')

    def test_multiboard(self):
        idx=fixture('BUS6',self.root)
        d=json.loads(idx.read_bytes())
        profile=d['profile']
        profile['boards']['b2']=dict(uuid='b2')
        profile['pcbs']['p2']=dict(uuid='p2',board='b2')
        idx.write_text(json.dumps(d),encoding='utf8')
        (self.root/'pcb/B.epcb2').write_text(
            '{"type":"DOCHEAD"}||{"docType":"PCB","uuid":"p2"}|\n'
            '{"type":"META","id":"m"}||{"board":"b2"}|\n',encoding='utf8')
        self.assertEqual(n.audit('BUS6',idx)['reason'],'SELECT_PCB_FILENAME')
        self.assertEqual(n.audit('BUS6',idx,'A.epcb2')['status'],'FOLDER_FIELDS_MATCH')
        self.assertEqual(n.audit('BUS6',idx,'B.epcb2')['reason'],'NO_LINKED_SHEETS')

        profile['pcbs']['p2']['board']=''
        idx.write_text(json.dumps(d),encoding='utf8')
        file=self.root/'pcb/B.epcb2'
        file.write_text(file.read_text('utf8').replace('"b2"','""'),encoding='utf8')
        self.assertEqual(n.audit('BUS6',idx,'A.epcb2')['status'],'FOLDER_FIELDS_MATCH')
        self.assertEqual(n.audit('BUS6',idx,'B.epcb2')['reason'],'UNLINKED_PCB')

    def test_full_via_size_shift(self):
        for row in self.rows['vias']:
            row[3]=20.0
            row[4]=34.0
        r=self.live(drc=True)
        self.assertEqual(r['liveDiff'],{'vias':dict(missing=38,extra=38)})
        self.assertEqual(r['matchedFields'],['nets','pads','parts','tracks'])
        self.assertEqual(r['nativeDRC'],'NOT_RUN')
        self.assertEqual(self.commands.count('invoke'),1)
        v=r['viaAudit']
        self.assertEqual(v['strict'],0)
        self.assertEqual(v['overlap']['netXY'],38)
        self.assertEqual(v['overlap']['size'],0)
        self.assertEqual(v['pairing']['unique'],38)
        self.assertEqual(v['pairing']['delta']['hole']['changed'],38)
        self.assertNotIn('VCC',json.dumps(v))

    def test_via_coordinate_shift(self):
        for row in self.rows['vias']:
            row[1]+=0.00001
        r=self.live()
        self.assertEqual(r['status'],'BLOCKED')
        v=r['viaAudit']
        self.assertEqual(v['overlap']['size'],38)
        self.assertEqual(v['overlap']['xy'],0)
        self.assertEqual(v['pairing']['delta']['x']['maxAbsMil'],0.00001)
        self.assertEqual(v['pairing']['delta']['outer']['changed'],0)

    def test_via_net_swap(self):
        a,b=self.rows['vias'][:2]
        a[0],b[0]=b[0],a[0]
        v=self.live()['viaAudit']
        self.assertEqual(v['overlap']['net'],38)
        self.assertEqual(v['pairing']['netChanged'],2)
        self.assertEqual(v['strict'],36)

    def test_via_duplicate(self):
        self.rows['vias'][0]=self.rows['vias'][1]
        v=self.live()['viaAudit']
        self.assertEqual(v['strict'],37)
        self.assertEqual(v['pairing']['unique'],36)

    def test_via_order(self):
        self.rows['vias'].reverse()
        r=self.live()
        self.assertEqual(r['status'],'LIVE_FIELDS_MATCH')
        self.assertEqual(r['viaAudit']['strict'],38)
