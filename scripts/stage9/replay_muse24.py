"""Pinned S22–24 evidence review. Requires Python 3.12, Node 24 and the two original ZIPs."""
import base64
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from accept24 import ROOT, CASES, c, need, same_design, validate, quality, materials99, channels14
from edit_review import native
from studio import handle_reopen, handle
from proof24 import check, linked
from record21 import verify

KIT = '6ac4cbe10e2f621003cfca365cf52b331d379541ced499e01b4a993d69a4266b'
MUSE = '42701cd803e8673cfab48251f74cf999486dd1251b9bf27934551d16f5a9a904'
PREFIX = 'CostPilot_S22_S23_S24/'
# Read visually from eight distinct PDFs. The runner verifies their identity, not the EDA itself.
TIMES = {'ADC4':['20:03:08','20:03:19'], 'ADC6':['20:09:27','20:09:38'],
         'NODE4':['20:16:00','20:16:16'], 'NODE6':['20:23:28','20:23:42']}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def unpack(kit, returned, tmp):
    for path, digest in [(kit,KIT),(returned,MUSE)]:
        need(0 < path.stat().st_size < 40000000 and sha(path.read_bytes()) == digest,'ARCHIVE')
    with ZipFile(kit) as k, ZipFile(returned) as z:
        for arc, count in ((k,334),(z,130)):
            need(len(arc.namelist()) == len(set(arc.namelist())) == count and arc.testzip() is None,'CRC')
        manifest = PREFIX+'SHA256SUMS.txt'
        paths = {manifest}
        for row in k.read(manifest).decode().splitlines():
            digest, name = row.split('  ',1)
            need(sha(k.read(PREFIX+name)) == digest,'MANIFEST')
            paths.add(PREFIX+name)
        need(paths == set(k.namelist()),'KIT_FILES')
        for arc, prefixes in [(k,(PREFIX+'samples24/',)),(z,('native/','workbench/','offline/'))]:
            for name in arc.namelist():
                if name.startswith(prefixes) and not name.endswith(('.py','.pid','/')):
                    path = tmp/name
                    need(path.resolve().is_relative_to(tmp.resolve()),'PATH')
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(arc.read(name))


def original(base,k):
    return base/'native'/(k+'.epro2')


def verify_quote(path, key, mode, files, base, browser=False):
    row = read(path)
    need(row['origin']['sha256'] == c.bridge.sha(original(base,key)),'ORIGIN')
    need(row['realQuote']=='INCOMPLETE' and row['verifiedSavingsCNY'] is None
         and row['allowPurchase'] is row['release'] is False,'RELEASE')
    need(row['response']['status']=='RESPONSE_CHANGED' and row['response']['changedParts']==['C11','C13'],'RC')
    cmp = row['pair']['comparison']
    amounts = (78,78) if key.startswith('adc') else (129,129)
    if mode == 'INPUT':
        amounts = (72,69) if key.startswith('adc') else (123,120)
        need(linked(row,files)=='DIGEST_MATCH_CONTENT_UNVERIFIED','PROOFS')
    need(cmp['mode']==mode and [cmp['before'],cmp['after']]==[v*10000 for v in amounts],'PRICE')
    if browser:
        check(path,original(base,key),files if mode=='INPUT' else [])
    else:
        verify(path)
    report = read(base/key/'report.json')
    for version, obj, suffix in [('after',row,'v1'),('before',row['pair'],'v0')]:
        raw = base64.b64decode(obj['project']['archive'],validate=True)
        fixed = base/key/report[version]['file']
        if not browser:
            need(fixed.read_bytes()==raw,'FROZEN_BYTES')
        else:
            if mode=='DEMO':
                need((path.parent/(path.stem.split('-')[0]+'-'+suffix+'.epro2')).read_bytes()==raw,'DOWNLOAD')
            with TemporaryDirectory() as tmp:
                copy = Path(tmp)/obj['project']['file']
                need(copy.parent==Path(tmp),'PATH')
                copy.write_bytes(raw)
                need(same_design(copy,fixed),'BROWSER_DESIGN')
    return dict(hash=sha(path.read_bytes()),mode=mode,amountsCNY=list(amounts),status=row['evidence']['status'])


def verify_native(base, folder, t):
    key = t['case']
    d = folder/key
    src = base/t['file']
    need(c.bridge.sha(src)==t['sha256'],'TARGET')
    native(src,d)
    p = d/'after.epro2'
    grade = quality.assess(p)
    need(grade['score']==t['score'] and not grade['issues'],'GRADE')
    rows = materials99.inspect(c.docs(p),key[:-1])['rows']
    need(rows==read(base/key.lower()/'report.json')['after']['rows'],'BOM')
    for name in ('schematic','pcb'):
        props = {r['props']['Designator']:r['props'] for r in read(d/(name+'.enet'))['components'].values()}
        for ref in ('C11','C13'):
            need(props[ref]['Value']=='C0603C153K1RACTU' and props[ref]['Supplier']=='C2170129','ENET')
    raw = json.dumps(dict(op='reopen',archive=base64.b64encode(p.read_bytes()).decode())).encode()
    res = handle_reopen(raw)
    need(res['status']=='GENERATED' and res['origin']['sha256']==c.bridge.sha(p),'REENTRY')
    need(res['origin']['profile']==key and res['origin']['pins']==t['pins'],'PROFILE')
    need(res['origin']['cacheRemoved']==(4 if key.endswith('4') else 5),'POUR')
    inspected = handle(json.dumps(dict(op='inspect',session=res['session'],revision=1)).encode())
    need(inspected['status']=='INSPECTED' and inspected['archive']==res['archive'],'INSPECT')
    with TemporaryDirectory() as tmp:
        copy = Path(tmp)/res['file']
        copy.write_bytes(base64.b64decode(res['archive'],validate=True))
        need(same_design(src,copy),'DESIGN')
        filters = channels14.filters(c.docs(copy))
        need([f['nominal'] for f in filters]==['15n']*5+['10n']*3,'FILTERS')
    return dict(target=t['sha256'],score=t['score'],components=len(rows),origin=res['origin'],
                reentry='BACKEND_MATCH',reentryScreenshot='MISSING',manualDRC=dict(
                    times=TIMES[key],checksEach=126,issuesEach=0,airwires='UNKNOWN'),
                files={p.name:sha(p.read_bytes()) for p in sorted(d.iterdir())})


def replay(kit,returned):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        unpack(kit,returned,root)
        base = root/PREFIX/'samples24'
        off = root/'offline/results'
        batch, = off.glob('S24_*')
        q = off/'quotes24'
        files = [q/(name+'.txt') for name in ['A','B','mapping']]
        records = {}
        for k in CASES:
            d = batch/k
            report = read(d/'report.json')
            validate(k,original(base,k),d,report)
            ref = read(base/k/'report.json')
            for stage in ['before','after']:
                need(same_design(d/report[stage]['file'],base/k/ref[stage]['file']),'COPY')
            for suffix, mode in (('_demo','DEMO'),('_test','INPUT')):
                records[k+suffix] = verify_quote(q/(k+suffix+'.json'),k,mode,files,base)
        wb = root/'workbench'
        lines = (wb/'run-log.txt').read_text(encoding='utf8').splitlines()
        need(sum(s.startswith('PASS ') for s in lines)==41 and not any(s.startswith('FAIL') for s in lines),'LOG')
        need(len(list(wb.glob('step*/*.png')))==27,'SCREENSHOTS')
        for name,key,mode in [('adc','adc4','DEMO'),('node6','node6','DEMO'),('adc-paired','adc4','INPUT')]:
            records[name] = verify_quote(wb/'downloads'/(name+'-record.json'),key,mode,files,base,True)
        targets = read(base/'targets.json')
        need(targets==read(ROOT/'evidence99/targets24.json'),'TARGETS')
        native_data = {t['case']:verify_native(base,root/'native',t) for t in targets}
        return dict(date='2026-12-23',kit=KIT,returned=MUSE,offlineSteps=52,workbenchLogPass=41,
                    records=records,native=native_data,realQuote='INCOMPLETE',verifiedSavingsCNY=None,
                    allowPurchase=False,release=False)


if __name__ == '__main__':
    result = replay(*map(Path,sys.argv[1:]))
    need(result==read(ROOT/'evidence99/muse24.json'),'RECEIPT')
    print('MATCH S22-S24 | 4 native exports reopened via backend | PDF observations pinned | release=false')
