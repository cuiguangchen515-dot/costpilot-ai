"""S9.7 independent download replay and post-import evidence gate."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import json
import sys

from grade_review import catalog, evidence, identity, canonical, native, quality, core, check, contents, strict
from review import replay, ROOT
import bus_layout

PROFILES={'BUS4':(4,88.6,33,[3,4]),'BUS6':(6,87.1,38,[3])}

def regression():
    data=catalog()
    for k,(layers,score,vias,shared) in PROFILES.items():
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/('CP97_BASE_'+k+'.epro2')
            core._materialize(next(p for p in core.CATALOG['BUS'] if p['layers']==layers),src)
            path,_,plan=bus_layout.make(src,tmp,'CP97_'+k,layers)
            grade=quality.assess(path)
            check(grade['score']==score and grade['metrics']['vias']==vias and
                  plan['sharedVcc']==shared and grade['gate']=='PENDING_NATIVE_DRC','LAYOUT_REGRESSION')
            row=data['profiles'][k]
            row['textOnly']=dict(score=row['best'],decision=row['decision'])
            row.update(best=score,decision=grade['decision'],layout=plan,finalMetrics=grade['metrics'])
            print(k,'LAYOUT',score,'vias',vias,'shared',shared,grade['gate'])
    check(all(r['decision']=='GEOMETRY_OK' for r in data['profiles'].values()),'CATALOG_GATE')
    return data

def read_candidate(folder,k):
    layers,score,vias,shared=PROFILES[k]
    root=folder/'layout'
    case=strict((ROOT/'brain/demands.json').read_bytes())[3]
    prompt=case['text'].replace('四层',('六层' if layers==6 else '四层'))
    source=root/replay(root,k,[prompt],['VALID'],'mock',make=True)
    check(source.name.startswith('CPAI1_'+k+'_'),'PROFILE')
    proof=strict((root/(k+'-score.json')).read_bytes())
    original=quality.assess(source)
    candidate=proof['candidate']
    name=candidate['file']
    check(re.fullmatch('CP97_'+k+r'_[a-f0-9]{12}\.epro2',name),'FILE')
    target=root/name
    check(not target.is_symlink() and target.stat().st_size<2000000,'ARCHIVE')
    with TemporaryDirectory() as tmp:
        test,edits,plan=bus_layout.make(source,tmp,target.stem,layers)
        check(contents(target)==contents(test),'LAYOUT_ARCHIVE')
    grade=quality.assess(target)
    expected=core.result('CANDIDATE',source=original['sha256'],quality=grade,file=name,changes=edits,
                         sha256=grade['sha256'],layout=plan,nativeDRC='NOT_RUN')
    check(canonical(proof)==canonical(dict(original=original,candidate=expected,release=False)),'LAYOUT_REPORT')
    check(grade['score']==score and grade['metrics']['vias']==vias and plan['sharedVcc']==shared
          and grade['gate']=='PENDING_NATIVE_DRC','LAYOUT_SCORE')
    for w in ('1366','390'):
        f=root/(k+'-'+w+'.png')
        check(1024<f.stat().st_size<4000000 and f.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'),'LAYOUT_SCREENSHOT')
    print(k,original['score'],'->',plan['textOnlyScore'],'->',grade['score'],grade['gate'])
    return candidate,target

def prepare(folder):
    evidence(folder)
    rows={k:read_candidate(folder,k) for k in PROFILES}
    check(canonical(strict((folder/'scores.json').read_bytes()))==canonical(regression()),'CATALOG_DRIFT')
    dest=folder/'import97'
    dest.mkdir()
    for k,(record,file) in rows.items():
        with (dest/file.name).open('xb') as f:f.write(file.read_bytes())
        root=folder/'eda'/k
        root.mkdir(parents=True)
        facts=identity(k,record)
        facts.update({field:None for field in ('saved','closedBoth','reopened','noManualEdits',
                      'textClear','silkClear','c1Aligned','vccChecked','allZonesRepoured')})
        facts.update({k:dict(items=None,errors=None,ratsnest=None) for k in ('first','second')})
        (root/'review.json').write_text(json.dumps(facts,indent=2)+'\n','utf8')
        print('ISOLATED_IMPORT',k,file.name)
    print('QUALITY_EXPORTS_MATCH LAYOUT_EXPORTS_MATCH release=false')

def gate(folder,k):
    record,src=read_candidate(folder,k)
    check(src.read_bytes()==(folder/'import97'/src.name).read_bytes(),'IMPORT_DRIFT')
    root=folder/'eda'/k
    facts=strict((root/'review.json').read_bytes())
    result=quality.acceptance(record['quality'],facts,identity(k,record))
    check(result=='RECORDS_MATCH_PENDING_VISUAL_REVIEW',result)
    for key in ('c1Aligned','vccChecked','allZonesRepoured'):
        check(facts.get(key) is True,'REVIEW_'+key)
    check((root/'notes.md').read_text('utf8').strip(),'NOTES')
    native(src,root)
    for stage in ('before','after'):
        path=root/(stage+'.epro2')
        grade=quality.assess(path)
        check(dict(grade,sha256=record['sha256'])==record['quality'],'REOPEN_GRADE')
        check(not bus_layout.projections(core.bridge.pcb_of(core.docs(path))),'LABEL_PROJECTION')
    check((root/'drc1.pdf').read_bytes()!=(root/'drc2.pdf').read_bytes(),'DUPLICATE_DRC')
    screens=set()
    for tag in ('schematic','pcb','vcc'):
        f=root/(tag+'.png')
        check(1024<f.stat().st_size<32000000 and f.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'),'SCREENSHOT_'+tag)
        screens.add(core.bridge.sha(f))
    check(len(screens)==3,'DUPLICATE_SCREENSHOT')
    print(k,result,'release=false')

if __name__=='__main__':
    try:
        folder=Path(sys.argv[1])
        cmd=sys.argv[2]
        if cmd=='catalog':
            data=regression()
            folder.mkdir(exist_ok=True)
            with (folder/'scores.json').open('x',encoding='utf8') as f:
                json.dump(data,f,sort_keys=True,ensure_ascii=False,indent=2)
            print('CATALOG_MATCH 12 geometry, 2 BUS text-only BLOCKED, nativeDRC=NOT_RUN release=false')
        elif cmd=='prepare':
            prepare(folder)
        elif cmd in PROFILES:
            gate(folder,cmd)
        else:
            raise ValueError('COMMAND')
    except Exception as error:
        print('BLOCKED',type(error).__name__,str(error)[:130],'release=false')
        sys.exit(2)
