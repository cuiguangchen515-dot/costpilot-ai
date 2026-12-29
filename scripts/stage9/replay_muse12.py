"""Replay only the reviewed pair of ZIPs using the local checkout. No GUI or network."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import hashlib,json,sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(ROOT/'scripts/stage9')]
from check_rc1_native import offline,need,project
from edit_review import native
import core_tools as c,quality,rc_sheet,review12,compare12
KIT='303ada9922a3136e64140c14c1676c72640a3389c6ce387b1d8ac873fa9548ec'
RETURN='de1c6972a48cf5cba2fe6fde4da37008a39c8ffe83c93c6195c819d8f3d4aeb0'
# These observations came from reading the eight PDFs, not from the offline runner.
CASES=[
 ('CP11_RC_12e0af3205f1','08:36:42','08:37:01'),
 ('CP10_TIMER_0f5b1f2bde','08:42:47','08:43:04'),
 ('CP10_BUS4_d2f17503af','08:48:18','08:48:36'),
 ('CP11_NODE6_036e3cf32b','08:56:00','08:56:16')]
def sha(data):
    return hashlib.sha256(data).hexdigest()

def same_design(a,b):
    d=c.docs(a)
    for (kind,_),rows in d.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            for _,v in c.items(rows,'META'):
                need(v['title']==a.stem,'TITLE')
                v['title']=b.stem
    if rc_sheet.active(d):
        rc_sheet.stamp(d,b.stem)
    else:
        c.sync_new_frame(d,b.stem)
    return d==c.docs(b)

def audit(kit,returned):
    for p,d in ((kit,KIT),(returned,RETURN)):
        need(0<p.stat().st_size<20000000 and sha(p.read_bytes())==d,'UNREVIEWED_ARCHIVE')
    with TemporaryDirectory() as tmp,ZipFile(kit) as source,ZipFile(returned) as z:
        need(source.testzip() is None and z.testzip() is None,'CRC')
        root=Path(tmp)
        prefix='CostPilot_S10_S11_S12/'
        manifest=source.read(prefix+'SHA256SUMS.txt').decode().splitlines()
        need(len(manifest)==314 and all(sha(source.read(prefix+v[66:]))==v[:64] for v in manifest),'MANIFEST')
        names=[i.filename for i in z.infolist() if not i.is_dir()]
        need(len(names)==len(set(names))==63,'COUNT')
        hashes={n:sha(z.read(n)) for n in names}
        files={}
        for n in names:
            if n.startswith('combined_f4fe9499/'):
                (root/Path(n).name).write_bytes(z.read(n))
            if n.startswith('native/'):
                num=int(re.search(r'Z-(\d+)[.-]',n)[1])
                need(num not in files,'DUPLICATE')
                files[num]=n
        need(set(files)==set(range(32)),'INDEX')
        offline_report=json.loads((root/'report.json').read_bytes())
        readback=review12.audit(root)
        expected=json.loads((ROOT/'brain/demands.json').read_bytes())
        need(offline_report['status']=='OFFLINE_PASS' and offline_report['release'] is False and
             offline_report['s9Evidence']=='MATCH','STATUS')
        need([(r['case'],r['text'],r['result']) for r in offline_report['cases']]==
             [(r['case'],r['text'],r['status']) for r in expected],'DEMANDS')
        need(offline_report['comparison']==compare12.compare((root/'quotes.csv').read_bytes()),'COST')
        targets={}
        for r,a in zip(offline_report['profiles'],readback['profiles'],strict=True):
            need((r['profile'],r['before'],r['after'],r['sha256'],r['overlapBefore'],r['overlapAfter'])==
                 (a['profile'],a['before'],a['after'],a['sha256'],a['overlapsBefore'],a['overlapsAfter']),'GRADE')
            need(project(root/r['control'])==r['controlSha256'] and r['output']==a['file'],'CONTROL')
            if 'combination' in r:
                comb=r['combination']
                need(project(root/comb['file'])==comb['sha256'] and
                     comb['source']['layers']==comb['target']['layers'] and comb['target']['id']=='NODE','COMBO')
                targets[r['profile']]=comb['file']
        need(set(targets)=={'BUS4','BUS6','ADC4','ADC6'} and len(set(targets.values()))==4,'SCOPE')
        flow=json.loads((root/'RC_flow.json').read_bytes())
        need([x['ref'] for x in flow['plan']['steps']]==['R1','C1'] and
             [x['deltaCNY'] for x in flow['afterDemo']]==['0.75']*3,'DEMO')
        rows=[]
        for index,(tag,t1,t2) in enumerate(CASES):
            path=root/(tag+'.epro2')
            path.write_bytes(source.read(prefix+'samples12/'+path.name))
            folder=root/tag
            folder.mkdir()
            artifacts={}
            for offset,role in enumerate(('before.epro2','drc1.pdf','drc2.pdf','after.epro2',
                                           'pcb.enet','pcb.png','schematic.enet','schematic.png')):
                n=files[8*index+offset]
                need(n.endswith(Path(role).suffix) and (role.endswith('.pdf') or tag in n),'FILENAME')
                (folder/role).write_bytes(z.read(n))
                artifacts[role]=dict(name=n,sha256=hashes[n])
            native(path,folder)
            grade=quality.assess(path)
            doc=c.docs(path)
            pcb=c.bridge.pcb_of(doc)
            counts=c.audit(path,c.pin_map(pcb))
            for phase in ('before','after'):
                other=folder/(phase+'.epro2')
                project(other)
                need(dict(quality.assess(other),sha256=grade['sha256'])==grade,'GEOMETRY_DRIFT')
            peers=[flow['edited']] if not index else [p.name for p in root.glob(tag.rsplit('_',1)[0]+'_*.epro2') if p!=path]
            need(len(peers)==(2 if index==3 else 1) and all(same_design(root/n,path) for n in peers),'OFFLINE_LINK')
            rows.append(dict(project=tag,sha256=project(path),counts=counts,score=grade['score'],
                design='MATCH_EXCEPT_FILL',nets='MATCH',offlineSameAfterTitle=sorted(peers),
                unbound=sorted(k for k,(_,v) in c.attrs(pcb).items() if v['Supplier']=='UNBOUND'),
                drc=[dict(time=t,checked=126,issues=0) for t in (t1,t2)],secondAirwires=0,
                tabSequence='OPERATOR_REPORTED',artifacts=artifacts))
        return dict(kit=KIT,returned=RETURN,files=len(names),date='2026-12-23',version='V4.1.128',
                    status='OFFLINE_AND_FOUR_NATIVE_SAMPLES_MATCH',native=rows,offline=readback,
                    demands=10,combined='MUSE_PASS',regression12='10_OPERATOR_REPORTED',
                    browserClicks='NOT_VERIFIED',realQuote='INCOMPLETE',verifiedSavingsCNY=None,release=False)

if __name__=='__main__':
    sys.addaudithook(offline)
    result=audit(Path(sys.argv[1]),Path(sys.argv[2]))
    need(result==json.loads((ROOT/'evidence99/muse12.json').read_bytes()),'RECEIPT')
    print('MATCH: frozen Muse return + reviewed DRC pages. UI not verified. release=false')
