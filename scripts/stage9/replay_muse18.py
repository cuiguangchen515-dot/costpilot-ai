"""Read-only replay for two pinned S16-18 archives. PDF observations are manual."""
import csv
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(ROOT/'scripts/stage9')]
from check_rc1_native import need, offline
import accept18
import core_tools as c
import materials99
import quality
from edit_review import native
from replay_muse12 import same_design

KIT = 'a40cbb0861e9f3f83610d0938ab7dc44dcaea23fa660498c7964c6c03b114acb'
RETURN = '3b53daf6a23a0228290a0d15dd556a0b53359c78f1988154efd83531eda0e2fe'
PREFIX = 'CostPilot_S16_S17_S18/'
TIMES = {'ADC4':['15:41:35','15:41:44'], 'NODE4':['15:47:05','15:47:17'],
         'ADC6':['15:53:52','15:54:06'], 'NODE6':['15:59:58','16:00:13']}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def extract(kit, returned, tmp):
    for p, h in [(kit, KIT), (returned, RETURN)]:
        need(p.stat().st_size < 40000000 and sha(p.read_bytes()) == h, 'UNREVIEWED_ARCHIVE')
    with ZipFile(kit) as k, ZipFile(returned) as z:
        for arc in (k, z):
            names = arc.namelist()
            need(len(set(names)) == len(names) and arc.testzip() is None, 'ZIP')
        manifest = PREFIX+'SHA256SUMS.txt'
        entries = k.read(manifest).decode().splitlines()
        found = {manifest}
        for line in entries:
            digest, name = line.split('  ', 1)
            need(sha(k.read(PREFIX+name)) == digest, 'MANIFEST')
            found.add(PREFIX+name)
        need(len(entries) == 312 and found == {n for n in k.namelist() if not n.endswith('/')}, 'KIT')
        need(len([n for n in z.namelist() if not n.endswith('/')]) == 166, 'RETURN')
        for arc, prefixes in [(k, (PREFIX+'samples18/',)), (z, ('workbench/','native/','offline/'))]:
            for n in arc.namelist():
                if n.startswith(prefixes) and not n.endswith('/'):
                    p = tmp/n
                    need(p.resolve().is_relative_to(tmp.resolve()), 'PATH')
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(arc.read(n))


def native_checks(base, tmp):
    out = {}
    for t in read(base/'targets.json'):
        key = t['case']
        d, src = tmp/'native'/key, base/t['file']
        need(sha(src.read_bytes()) == t['sha256'], 'TARGET')
        native(src, d)
        after = d/'after.epro2'
        doc = c.docs(after)
        pcb, page = c.bridge.pcb_of(doc), c.page(doc)
        uid, = [i for i,_ in c.items(page,'COMPONENT') if c.children(page,i).get('Designator')=='C17']
        box, = [quality.sheet_box(v) for _,v in c.items(page,'ATTR')
                if v['parentId']==uid and v['key']=='Nominal']
        g = quality.assess(after)
        need(g['decision']=='GEOMETRY_OK' and not g['issues'] and g['score']==t['score'], 'GEOMETRY')
        need(len(list(d.iterdir()))==11, 'EVIDENCE')
        pages = {name:sha((d/(name+'.pdf')).read_bytes())
                 for name in ('open','closed','reopened','drc1','drc2')}
        out[key] = dict(frozen=t['file'], sha256=t['sha256'], after=sha(after.read_bytes()),
                        components=len(c.attrs(pcb)), pins=len(c.pin_map(pcb)),
                        pours=len(list(c.items(pcb,'POURED'))), score=g['score'], C17=list(box),
                        manualPDF=dict(pageHashes=pages, times=TIMES[key], itemsEach=126,
                                       issuesEach=0, airwires='UNKNOWN'))
    need(set(out)==set(TIMES),'CASES')
    return out


def designs(base, tmp):
    actual, = (tmp/'offline').iterdir()
    accept18.audit(actual)
    steps = 0
    for key in accept18.CASES:
        a, b = actual/key, base/key
        x, y = read(a/'report.json'), read(b/'report.json')
        def trace(report):
            return [[s[k] for k in ('op','status','version','reason')] for s in report['trace']]
        need(trace(x)==trace(y) and x['realQuote']=='INCOMPLETE', 'TRACE')
        steps += len(x['trace'])
        for p,q in zip(x['projects'], y['projects'], strict=True):
            need(same_design(a/p['file'], b/q['file']), 'OFFLINE_DESIGN')
    need(steps==62,'STEPS')


def studio(base, wb, cases):
    files = {p.parent.name:p for p in wb.rglob('*.epro2')}
    reports = {p.parent.name:read(p) for p in wb.rglob('CostPilot_*.json')}
    hashes = {k:sha(p.read_bytes()) for k,p in files.items()}
    need(len(files)==12 and len(reports)==9,'DOWNLOADS')
    for key,j in reports.items():
        need(j['version']=='S16-S18' and j['mode']=='mock' and not j['release']
             and j['nativeDRC']=='NOT_RUN', 'MODE')
        if key=='before-edit':
            need(hashes[key]==j['project']['sha256'], 'V0')
        elif 'copy' in key:
            rec = j['copies'][-1]
            need(rec['sha256']==hashes[key] and rec['source']==j['edit']['sha256'], 'COPY')
            name = files[key].name.split('_')[1]
            need(same_design(files[key], base/cases[name]['frozen']), 'WB_DESIGN')
        else:
            need(hashes[key]==j['edit']['sha256'], 'EDIT')
            rows = materials99.inspect(c.docs(files[key]),'ADC')['rows']
            need(rows==j['edit']['graph']['materials']['rows'], 'MATERIALS')
    need(hashes['V2-fix']==hashes['main-after-extend'], 'MAIN_OVERWRITTEN')
    need(hashes['adc6-main-after']==reports['adc6-node6-copy']['edit']['sha256'], 'ADC6')
    def bom(k):
        return {row['ref']:row for row in materials99.inspect(c.docs(files[k]),'ADC')['rows']}
    before, v2, undo = (bom(k) for k in ('before-edit','V2-fix','after-undo'))
    need(len(v2)==25 and undo==dict(v2,C17=before['C17']), 'UNDO')
    need([v2['C'+str(i)]['supplier'] for i in range(10,18)]==['C2170129']*4+['']*3+['C57112'], 'BIND')
    csvfile, = wb.rglob('*.csv')
    rows = [r for r in csv.reader(csvfile.read_text(encoding='utf-8-sig').splitlines()) if r][1:]
    need(len(rows)==25 and {r[0] for r in rows}==set(v2), 'BOM_COUNT')
    for r in rows:
        need(r[1]=='1' and r[-1]==hashes['V2-fix'] and [r[i] for i in (0,2,3,4,5,7)]==
             [v2[r[0]][k] for k in ('ref','nominal','model','footprint','supplier','channel')],'BOM')
    g = quality.assess(files['V2-fix'])
    need([x['kind'] for x in g['issues']]==['SHEET_EDGE'], 'ORIGINAL_EDGE')
    return hashes

def quotes(step, hashes):
    out = {}
    def one(name):
        p, = (step/name).glob('*.json')
        return read(p)
    for key,copy in [('adc4','adc4-copy-fix'),('node4','node4-copy')]:
        data = one(key+'-quote')
        book, r = data['book'], data['result']
        prev, current = one(key+'-template'), one(key+'-template-fix2')
        need(prev['sha256']==hashes[copy] and prev['groups']==current['groups']==book['groups'], 'GROUPS')
        need(current['sha256']==book['sha256']==r['sha256'] and
             r['sha256'] not in hashes.values(), 'SESSION_BOUNDARY')
        need(book['mode']==r['mode']=='DEMO' and r['boards']==book['boards']==3
             and r['status']=='SIMULATION_ONLY' and r['realQuote']=='INCOMPLETE'
             and r['verifiedSavingsCNY'] is None and not r['allowPurchase'] and not r['release'], 'DEMO')
        qty = [g['required'] for g in book['groups']]
        for i,k in enumerate(('channelA','channelB')):
            need(r[k]==15000+sum(n*(1+(i+j)%2)*10000 for j,n in enumerate(qty)), 'CHANNEL')
        need(r['total']==30000+sum(qty)*10000 and r['freight']==30000,'SPLIT')
        out[key] = dict(groups=len(qty), template=prev['sha256'], ledger=r['sha256'],
                        sameDownloadedFile=False, demoCNY=[r[k]/10000 for k in ('channelA','channelB','total')])
    for suffix,status in [('empty','INCOMPLETE'),('filled','PENDING_REVIEW')]:
        result = one('synthetic-'+suffix+'-mappings')['result']
        need(result['status']==status and not result['allowPurchase'] and not result['release']
             and result['verifiedSavingsCNY'] is None,'SYNTHETIC')
    return out


def audit(kit, returned):
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        extract(kit, returned, tmp)
        base = tmp/PREFIX/'samples18'
        designs(base, tmp)
        cases = native_checks(base, tmp)
        hashes = studio(base,tmp/'workbench',cases)
        costs = quotes(tmp/'workbench/step5',hashes)
        return dict(kit=KIT, returned=RETURN, date='2026-12-23', native=cases, offlineSteps=62,
                    offlineDesigns=6, workbenchDownloads=hashes, originalC17='OPEN',
                    quoteComparison=costs, realQuote='INCOMPLETE', verifiedSavingsCNY=None,
                    allowPurchase=False, release=False)


if __name__=='__main__':
    sys.addaudithook(offline)
    result = audit(*map(Path,sys.argv[1:]))
    need(result==read(ROOT/'evidence99/muse18.json'),'RECEIPT')
    print('MATCH S16-18 | PDF observations pinned, not rerun | C17 main OPEN | DEMO only | release=false')
