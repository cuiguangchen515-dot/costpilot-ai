"""Recheck S7.3 on disk. Only an identified, reviewed human record supplies DRC counts."""
from pathlib import Path
import sys,json,hashlib,zipfile
from collections import Counter
from web73 import check73,docs,items,check,sha,pcb_of
from audit7 import contract,pins

def read(path):return json.loads(path.read_bytes())
def rowset(data):
    return Counter((k,t,i,json.dumps(v,sort_keys=True,ensure_ascii=False)) for k,rows in data.items() for t,i,v in rows)
def run(kit,ev,db,output):
    rows=read(db);result={}
    review=ev/'01_review.txt'
    # Bind the operator record to the exact evidence files it described.
    payloads=sorted(p for p in ev.glob('*/*') if p.name in ('before.epro2','after.epro2','after.enet'))
    binding=hashlib.sha256(''.join(sha(p) for p in payloads).encode()).hexdigest()
    reviewed=binding=='b8f1d21ba5b261e3ea0c4702b468b0642ba37d19467270d3ffcd630e7ee833e2' and sha(review)=='24c87cb365525c5ef7c7e47bf7dda30d5715d3ea8d277edb455c48e0a3edaa2b'
    listing=(kit/'SHA256SUMS.txt').read_text().splitlines()
    entries=[line.split('  ',1) for line in listing]
    check(len(entries)==33 and len({k for _,k in entries})==33,'KIT_SIZE')
    for h,k in entries:
        f=(kit/k).resolve()
        check(f.is_relative_to(kit.resolve()) and sha(f)==h,'KIT_HASH '+k)
    check(sorted((ev/'sha256-check.log').read_text().splitlines())==sorted(k+': OK' for h,k in entries),'KIT_LOG')
    for n in contract:
        folder=kit/'ref'/n
        project=kit/'projects'/('CP73_'+n+'_NATIVE.epro2')
        src=ev/n;pre=src/'before.epro2';post=src/'after.epro2';net=src/'after.enet'
        supplied=read(src/'comparison.json')
        check(supplied.get('reason')=='EPRU_EMPTY META' and supplied['decision']=='BLOCKED','OLD_DIAGNOSIS')
        before=check73(n,folder,pre,net);after=check73(n,folder,post,net)
        check(before['fills']==0 and set(before['issues'])=={'GND_POURS','NO_FRESH_FILL_RECORDS'} and not before['diff'],'BEFORE '+n)
        check(after['fileCheck']=='MATCH' and not after['issues'] and after['nativeDRC']=='UNKNOWN' and not after['release'],'AFTER '+n)
        other=read(src/'comparison-supplementary.json')
        other.pop('_note',None)
        check(after==other,'SUPPLEMENTARY '+n)
        seed,b,a=map(docs,[project,pre,post])
        check(seed.keys()==b.keys()==a.keys(),'DOCUMENT_SET')
        s0,s1,s2=map(rowset,[seed,b,a])
        missing=list((s0-s1).elements())
        check(not s1-s0 and len(missing)==1 and missing[0][:3]==(('CONFIG','CONFIG'),'META','META'),'IMPORT_DRIFT')
        added=list((s2-s1).elements())
        check(not s1-s2 and len(added)==2 and all(k[0]=='PCB' and kind=='POURED' for k,kind,i,_ in added),'UNEXPECTED_EDITS')
        for _,cache in items(pcb_of(a),'POURED'):
            check(any(shape.get('fill') and shape.get('path') for shape in cache['pourFill']),'EMPTY_POLYGON')
        d=read(folder/'routes.json');row,=[pair[0] for pair in rows if pair[0]['board']['name']==n]
        for data,ui in [('board','board'),('placement','positions'),('pads','pads'),('vias','vias'),('traces','traces'),('labels','labels')]:
            check(d[data]==row[ui],'FRONTEND_REFERENCE '+n+' '+ui)
        log=(src/'warn-log.txt').read_text(encoding='utf-8')
        imported=(src/'import-log.txt').read_text(encoding='utf-8')
        check('导入成功:CP73_'+n+'_NATIVE' in imported and 'g_passive' not in imported+log and '自动修复' not in imported+log,'IMPORT_LOG')
        check('存在未填充的铺铜图元' in log.split('导入成功:CP73_'+n+'_NATIVE')[-1],'INITIAL_WARNING')
        result[n]=dict(reference=row['hashes'],input=sha(project),before=sha(pre),after=sha(post),enet=sha(net),
            fileCheck=after['fileCheck'],parts=len(after['components']),pins=len(pins(n)),nets=len(set(pins(n).values())),
            traces=after['lines'],vias=after['vias'],fills=[before['fills'],after['fills']],attributeDelta=after['attributeDelta'],
            nativeDRC='UNKNOWN',reviewSHA=sha(review),release=False)
        if reviewed:
            result[n]['operatorReport']={'date':'2026-12-17','editor':'V4.1.128','reportedDRC':[0,0],'reportedUnrouted':[0,0],'drcPanelCaptured':False}
        print(n,after['fileCheck'],'attributes 0; two nonempty fills, no other document payload changes after re-pour; supplementary data agreed.')
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('6 files matched. Reviewed operator record:',reviewed,'DRC not independently machine-verified. release=false')
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
