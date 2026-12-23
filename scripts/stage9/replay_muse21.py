"""Replay only the pinned S19-S21 kit and Muse evidence. No native application is launched."""
import hashlib
import json
import base64
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from accept21 import ROOT, CASES, audit, snapshot, need, c, quality, channels14, materials99
from edit_review import native
from check_rc1_native import offline
from replay_muse12 import same_design

KIT = 'd95762700272baef37da6d6c2fae6c5ce2ffbcb152ae05e63f26cae5db0a245a'
MUSE = '77bd516dbcabf0e52f9d6e233546508e83849e692ec8a2131417185670282b3c'
PREFIX = 'CostPilot_S19_S20_S21/'
TIMES = {'ADC4':['18:54:44','18:54:56'], 'NODE4':['19:00:59','19:01:12'],
         'ADC6':['19:07:00','19:07:17'], 'NODE6':['19:13:49','19:14:04']}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def unpack(kit, returned, tmp):
    for path, expected in [(kit,KIT),(returned,MUSE)]:
        need(0<path.stat().st_size<40000000 and sha(path.read_bytes())==expected,'UNREVIEWED_ARCHIVE')
    with ZipFile(kit) as k, ZipFile(returned) as z:
        for arc in (k,z):
            need(len(arc.namelist())==len(set(arc.namelist())) and arc.testzip() is None,'CRC')
        manifest=PREFIX+'SHA256SUMS.txt'
        names={manifest}
        for row in k.read(manifest).decode().splitlines():
            hexdigest,rel=row.split('  ',1)
            need(sha(k.read(PREFIX+rel))==hexdigest,'KIT_HASH')
            names.add(PREFIX+rel)
        need(len(names)==324 and names==set(k.namelist()),'MANIFEST')
        need(len([n for n in z.namelist() if not n.endswith('/')])==137,'COUNT')
        for arc,prefixes in [(k,(PREFIX+'samples21/',)),(z,('offline/','native/','workbench/'))]:
            for n in arc.namelist():
                if n.startswith(prefixes) and not n.endswith('/'):
                    p=tmp/n
                    need(p.resolve().is_relative_to(tmp.resolve()),'PATH')
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_bytes(arc.read(n))


def designs(base, off):
    batch,=off.glob('S21_*')
    audit(batch)
    for key in CASES:
        a,b=read(batch/key/'report.json'),read(base/key/'report.json')
        need(a['trace']==b['trace'] and a['request']==b['request'],'TRACE')
        for stage in ('before','after'):
            need(same_design(batch/key/a[stage]['file'],base/key/b[stage]['file']),'DESIGN')
        quote=read(off/'quotes21'/(key+'.json'))
        for row,tag in [(quote,'after'),(quote['pair'],'before')]:
            need(row['project']['sha256']==row['book']['sha256']==b[tag]['sha256'],'QUOTE_BINDING')
            need(row['project']['rows']==b[tag]['rows'],'QUOTE_BOM')
            need(base64.b64decode(row['project']['archive'],validate=True)==
                 (base/key/b[tag]['file']).read_bytes(),'QUOTE_BYTES')
            expected=780000 if key.startswith('adc') else 1290000
            need(row['result']['total']==expected and row['result']['verifiedSavingsCNY'] is None,
                 'QUOTE_TOTAL')


def compare_restored(pairs,off):
    matches=[d.name for d in off.glob('record_*') if all(
        (d/name).is_file() and (d/name).read_bytes()==raw for name,raw in pairs)]
    need(len(matches)==1,'RESTORE')
    return matches[0]


def records(base,wb,off,tmp):
    out={}
    for step,version in [('browser',1),('step3',1),('step4',3)]:
        path=base/'browser/ADC4.json'
        if step!='browser':
            path,=(wb/step/'downloads').glob('CP21_record_*.json')
        data=read(path)
        pairs=[]
        for row in (data,data['pair']):
            item=row['project']
            raw=base64.b64decode(item['archive'],validate=True)
            need(sha(raw)==item['sha256']==row['book']['sha256']==row['result']['sha256'],'BINDING')
            need(row['result']['total']==780000 and row['result']['release'] is False,'DEMO_RESULT')
            need(Path(item['file']).name==item['file'],'NAME')
            pairs.append((item['file'],raw))
        need(len(pairs)==2 and data['book']['mode']=='DEMO' and data['version']==version,'RECORD')
        comp=data['pair']['comparison']
        need(comp['before']==comp['after']==780000 and comp['change']==0,'DEMO')
        details=dict(version=version,recordSHA256=sha(path.read_bytes()),simulatedCNY=[78,78])
        if step!='step4':
            details['restored']=compare_restored(pairs,off)
        for (name,raw),tag,s in zip(pairs,('V1','V0'),('step3','step1'),strict=True):
            p=tmp/name
            p.write_bytes(raw)
            ref=read(base/'adc4/report.json')['after' if tag=='V1' else 'before']
            need(same_design(p,base/'adc4'/ref['file']),'RECORD_DESIGN')
            if step=='browser':
                need((base/'browser'/name).read_bytes()==raw,'KIT_BROWSER_BYTES')
            elif step=='step3':
                need((wb/s/'downloads'/name).read_bytes()==raw and
                     (wb/'step3/record-restored'/name).read_bytes()==raw,'DOWNLOADED_BYTES')
            details[tag]=sha(raw)
        out[step]=details
    return out


def native_review(base,folder,records):
    out={}
    targets=read(base/'targets.json')
    need(targets==read(ROOT/'evidence99/targets21.json'),'FROZEN')
    for t in targets:
        k=t['case']
        d=folder/k
        src=base/t['file']
        need(sha(src.read_bytes())==t['sha256'],'TARGET_HASH')
        if k=='ADC4':
            need(records['browser']['V1']==t['sha256'],'CHAIN')
        native(src,d)
        # Generation audit expects no cached fill. The native audit above requires all fills.
        summary=snapshot(src,k[:-1],True)
        after=d/'after.epro2'
        grade=quality.assess(after)
        need(grade['score']==t['score'] and grade['decision']=='GEOMETRY_OK' and not grade['issues'],'REOPEN')
        doc=c.docs(after)
        need(channels14.filters(doc)==summary['filters'],'FILTERS')
        need(materials99.inspect(doc,k[:-1])['rows']==summary['rows'],'BOM')
        page=c.page(doc)
        uid,=[i for i,_ in c.items(page,'COMPONENT') if c.children(page,i).get('Designator')=='C17']
        bottom,=[quality.sheet_box(v)[-1] for _,v in c.items(page,'ATTR')
                 if v['parentId']==uid and v['key']=='Nominal']
        need(bottom==summary['C17Bottom'] and bottom<996,'C17')
        need(summary['score']==t['score'] and summary['counts']['pins']==t['pins'],'GEOMETRY')
        board=c.bridge.pcb_of(c.docs(d/'after.epro2'))
        hashes={p.name:sha(p.read_bytes()) for p in sorted(d.iterdir())}
        need(len(hashes)==11,'EVIDENCE')
        out[k]=dict(frozen=t['sha256'],components=len(summary['rows']),pins=t['pins'],
                    poured=len(c.items(board,'POURED')),C17Bottom=summary['C17Bottom'],
                    score=t['score'],files=hashes,
                    manualPDF=dict(times=TIMES[k],checksEach=126,issuesEach=0,airwires='UNKNOWN'))
    need(set(out)==set(TIMES),'NATIVE_CASES')
    return out


def replay(kit,returned):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        unpack(kit,returned,root)
        base=root/PREFIX/'samples21'
        off=root/'offline/results'
        designs(base,off)
        wb=records(base,root/'workbench',off,root)
        native_data=native_review(base,root/'native',wb)
        return dict(date='2026-12-23',kit=KIT,returned=MUSE,offlineSteps=60,offlineProjects=8,
                    records=wb,native=native_data,realQuote='INCOMPLETE',verifiedSavingsCNY=None,
                    allowPurchase=False,release=False)


if __name__=='__main__':
    sys.addaudithook(offline)
    result=replay(*map(Path,sys.argv[1:]))
    need(result==read(ROOT/'evidence99/muse21.json'),'RECEIPT')
    print('MATCH S19-S21 engineering and archive identity | PDF observations pinned, not rerun | DEMO only | release=false')
