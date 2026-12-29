"""Replay the two pinned S25-27 archives. Native DRC and UI observations are manual."""
import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from accept27 import ROOT, CASES, need, c, info, check, native25, same_design, review, call, COMMAND
from edit_review import native
from studio import handle_reopen, handle
import quality

KIT='552160d5c853c9a443b1f88982d87d643578b5492ce1b066239e494af4a2fc70'
MUSE='5f3da93f9bdd9fd5cfe250998794a6e2f29346d5f3dc084053fcc21e6bc50249'
PREFIX='CostPilot_S25_S26_S27/'
TIMES={'ADC4':['23:32:59','23:33:09'],'ADC6':['23:38:35','23:38:48'],
       'NODE4':['23:44:35','23:44:47'],'NODE6':['23:49:59','23:50:13']}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def unpack(kit,muse,tmp):
    for path,digest in ((kit,KIT),(muse,MUSE)):
        need(0<path.stat().st_size<30000000 and sha(path.read_bytes())==digest,'ZIP_IDENTITY')
    with ZipFile(kit) as k, ZipFile(muse) as z:
        for arc,count in ((k,337),(z,107)):
            need(len(arc.namelist())==len(set(arc.namelist()))==count and arc.testzip() is None,'CRC')
        manifest=PREFIX+'SHA256SUMS.txt'
        paths={manifest}
        for line in k.read(manifest).decode().splitlines():
            digest,name=line.split('  ',1)
            need(sha(k.read(PREFIX+name))==digest,'MANIFEST')
            paths.add(PREFIX+name)
        need(paths==set(k.namelist()),'KIT')
        for arc,prefixes in ((k,(PREFIX+'samples27/',)),(z,('native/','workbench/','offline/'))):
            for name in arc.namelist():
                if name.startswith(prefixes) and not name.endswith('/'):
                    p=tmp/name
                    need(p.resolve().is_relative_to(tmp.resolve()),'PATH')
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_bytes(arc.read(name))


def quotes(base,off,wb,tmp):
    # Run only the local calculator from the trusted checkout, never returned scripts.
    calc=tmp/'computed'
    subprocess.run(['node',str(ROOT/'scripts/stage9/test26.mjs'),str(base),str(calc)],check=True)
    originals=off/'split26'
    need({p.name for p in calc.iterdir()}=={p.name for p in originals.iterdir()},'QUOTE_FILES')
    for p in calc.iterdir():
        need(p.read_bytes()==(originals/p.name).read_bytes(),'QUOTE_'+p.name)
    result={}
    for name in CASES:
        book=read(calc/(name+'_TEST_ONLY.json'))
        r=read(calc/(name+'_result.json'))
        i,=[i for i,g in enumerate(book['groups']) if g['supplier']=='C2170129']
        item=r['picks'][i]
        need(item['a']==10 and item['b']==5 and r['verifiedSavingsCNY'] is None and
             r['difference']==100000 and r['allowPurchase'] is r['release'] is False,'SPLIT')
        result[name]=dict(whole=r['whole']/10000,split=r['total']/10000,allocation=item)
        if name in ('adc4','node6'):
            k=name.upper()
            template=read(wb/'step2'/(k+'_template.json'))
            record=read(wb/'step3'/(k+'_CP26_record.json'))
            key=template['sha256']
            need(template['groups']==book['groups'] and template['boards']==3,'GROUPS')
            need(record['book']==read(wb/'step3'/(k+'_filled.json'))==dict(book,sha256=key),'PRICE')
            need(record['result']==dict(r,sha256=key),'RECEIPT')
            result[name]['browserTemplate']=key
    return result


def browser(wb,base,reference,tmp):
    checks=read(wb/'checks.json')
    need(len(checks)==43 and all(row['pass'] is True for row in checks),'CHECKS')
    need(len(list(wb.glob('step*/*.png')))==28,'IMAGES')
    for k,src in [('RC',ROOT/'refs99/CP98_RC.epro2'),('BUS4',ROOT/'refs99/CP98_BUS4.epro2'),
                  ('NODE6',base/'native/node6.epro2')]:
        need(review(src)==read(wb/'step1'/('readonly-'+k+'.json')),'INVENTORY')
    copies=[]
    for suffix in ('','_modified','_restored'):
        raw=(wb/'step4'/('CP27_ADC4'+suffix+'.epro2'))
        with ZipFile(raw) as z:
            entry,=[n for n in z.namelist() if n.endswith('.epru')]
            p=tmp/(Path(entry).stem+'.epro2')
            p.write_bytes(raw.read_bytes())
        copies.append(p)
    before,edited,restored=copies
    need(same_design(before,reference) and same_design(restored,reference),'UNDO')
    origin=call('reopen',before)
    def send(**kw):
        return handle(json.dumps(dict(session=origin['session'],revision=1,**kw)).encode())
    preview=send(op='preview',version=0,text=COMMAND)
    reply=send(op='apply',version=0,ticket=preview['ticket'])
    replay=tmp/reply['file']
    replay.write_bytes(base64.b64decode(reply['archive'],validate=True))
    need(same_design(replay,edited) and send(op='undo',version=1)['archive']==origin['archive'],'EDIT')
    a,b=info(before),info(edited)
    need([f['hz'] for f in a['filters']]==[f['hz'] for f in b['filters']],'RESPONSE')
    need([x['ref'] for x,y in zip(a['rows'],b['rows'],strict=True) if x!=y]==['C15','C16'],'PARTS')
    return dict(museChecks=len(checks),screenshots=28,readOnly=['RC','BUS4','NODE6'],
                adc4EditUndo=[c.bridge.sha(p) for p in copies])


def inspect_case(t,base,folder,batch):
    k=t['case']
    key=k.lower()
    src=base/t['file']
    original=base/'native'/(key+'.epro2')
    need(c.bridge.sha(src)==t['sha256'] and c.bridge.sha(original)==t['input'],'TARGET')
    need(check(original,src)==read(base/key/'report.json'),'FROZEN')
    regenerated=read(batch/key/'report.json')
    rep=batch/key/regenerated['project']['file']
    need(rep.parent==batch/key and check(original,rep)==regenerated and same_design(rep,src),'FRESH')
    d=folder/k
    native(src,d)
    after=d/'after.epro2'
    doc=c.docs(after)
    grade=quality.assess(after)
    need(grade['score']==t['score'] and not grade['issues'],'QUALITY')
    tags=native25.silk(doc)
    need(tags==native25.silk(c.docs(src)) and all(t['layerId']==3 for t in tags.values()),'LABELS')
    board=c.bridge.pcb_of(doc)
    need(not any(v['layerId']==3 for _,v in c.items(board,'LINE')),'SILK_LINE')
    answer=call('reopen',after)
    origin=answer['origin']
    need(answer['styled'] and origin['profile']==k and origin['pins']==t['pins']
         and origin['sha256']==c.bridge.sha(after) and origin['cacheRemoved']==(4 if k.endswith('4') else 5),'REENTRY')
    inspected=handle(json.dumps(dict(op='inspect',session=answer['session'],revision=1)).encode())
    need(inspected['archive']==answer['archive'],'READBACK')
    with TemporaryDirectory() as td:
        p=Path(td)/answer['file']
        p.write_bytes(base64.b64decode(answer['archive'],validate=True))
        need(same_design(p,src),'REOPENED_DESIGN')
        refusal=handle_reopen(json.dumps(dict(op='polish',archive=answer['archive'])).encode())
        need(refusal.get('reason')=='ALREADY_STYLED','DUPLICATE_STYLE')
    return dict(target=t['sha256'],origin=origin,reentry='BACKEND_MATCH',duplicateStyle='BACKEND_BLOCKED',
                manualBrowserImport='OBSERVED' if k=='ADC4' else 'NOT_OBSERVED',museReentryScreenshot='MISSING',
                components=len(tags),manualDRC=dict(times=TIMES[k],checksEach=126,issuesEach=0,airwires='UNKNOWN'),
                files={p.name:sha(p.read_bytes()) for p in sorted(d.iterdir())})


def replay(kit,muse):
    with TemporaryDirectory() as td:
        tmp=Path(td)
        unpack(kit,muse,tmp)
        base=tmp/PREFIX/'samples27'
        off=tmp/'offline/results'
        wb=tmp/'workbench'
        targets=read(base/'targets.json')
        need(targets==read(ROOT/'evidence99/targets27.json'),'TARGETS')
        batch,=off.glob('S27_*')
        costs=quotes(base,off,wb,tmp)
        adc,=[t for t in targets if t['case']=='ADC4']
        click=browser(wb,base,base/adc['file'],tmp)
        cases={t['case']:inspect_case(t,base,tmp/'native',batch) for t in targets}
        return dict(date='2026-12-23',kit=KIT,returned=MUSE,native=cases,workbench=click,
                    costFixtures=costs,realQuote='INCOMPLETE',verifiedSavingsCNY=None,allowPurchase=False,release=False)


if __name__=='__main__':
    result=replay(*map(Path,sys.argv[1:]))
    need(result==read(ROOT/'evidence99/muse27.json'),'RECEIPT')
    print('MATCH S25-S27 | 4 native readbacks | PDF and UI observations pinned, not rerun | release=false')
