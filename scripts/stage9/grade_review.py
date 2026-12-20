"""Verify the browser's downloaded S9.6 reports independently of the UI."""
import json
import re
import sys
import tempfile
from pathlib import Path

from edit_review import canonical, native
from review import strict, contents, check, review
import core_tools as core
import quality
import lettering

CASES={'02':'RC','03':'LED','04':'BUS4','05':'NODE6'}
NATIVE=('LED','NODE6')


def catalog():
    rows={}
    for family,profiles in core.CATALOG.items():
        for params in profiles:
            key=family+str(params.get('layers',''))
            with tempfile.TemporaryDirectory() as folder:
                src=Path(folder)/('CP96_BASE_'+key+'.epro2')
                core._materialize(params,src)
                original=quality.assess(src)
                check(original['decision']!='UNKNOWN','PARSE '+key)
                result=original
                if original['issues']:
                    dest,changes=lettering.make(src,folder,'CP96_'+key)
                    result=quality.assess(dest)
                    check(changes and not result['issues'],'CHANGES '+key)
                check(result['decision']==('BLOCKED' if family=='BUS' else 'GEOMETRY_OK'),'OUTCOME '+key)
                rows[key]=dict(base=original['score'],issues=original['issues'],metrics=original['metrics'],
                               points=original['points'],best=result['score'],decision=result['decision'])
                print(key,original['score'],result['score'],result['decision'])
    check(len(rows)==12,'CATALOG')
    return dict(release=False,rules=quality.RULESET,threshold=quality.MIN_SCORE,profiles=rows)


def evidence(folder):
    review(folder/'mock')
    root=folder/'quality'
    checked={}
    for code,family in CASES.items():
        base=strict((folder/'mock'/(code+'.json')).read_bytes())['project']
        path=folder/'mock'/base['file']
        proof=strict((root/(family+'.json')).read_bytes())
        original=quality.assess(path)
        check(original==base['quality'] and proof['original']==original and proof['release'] is False,'ORIGINAL')
        for width in ('390','1366'):
            png=root/(family+'-'+width+'.png')
            check(not png.is_symlink() and 1024<png.stat().st_size<4000000 and
                  png.read_bytes()[:8]==bytes.fromhex('89504e470d0a1a0a'),'SCREENSHOT')
        if family=='RC':
            check('candidate' not in proof and original['decision']=='GEOMETRY_OK','CONTROL')
            continue
        copy=proof['candidate']
        filename=copy['file']
        check(re.fullmatch('CP96_'+family.rstrip('46')+r'_[a-f0-9]{12}\.epro2',filename),'FILENAME')
        patch=root/(family+'.epro2')
        with tempfile.TemporaryDirectory() as tmp:
            target,changes=lettering.make(path,tmp,Path(filename).stem)
            check(contents(target)==contents(patch),'CANDIDATE_ARCHIVE')
        score=quality.assess(patch)
        expected=core.result('CANDIDATE',quality=score,source=original['sha256'],
                             sha256=score['sha256'],file=filename,changes=changes,nativeDRC='NOT_RUN')
        check(canonical(expected)==canonical(copy),'REPORT_DRIFT')
        check(score['decision']==('BLOCKED' if family=='BUS4' else 'GEOMETRY_OK'),'GATE')
        if family in NATIVE:
            checked[family]=(copy,patch)
        print(family,original['score'],'->',score['score'],score['gate'])
    return checked


def identity(k,r):
    return dict(family=k,file=r['file'],sha256=r['sha256'])


def prepare(folder):
    targets=evidence(folder)
    directory=folder/'import96'
    directory.mkdir()
    for family,(copy,src) in targets.items():
        (directory/copy['file']).write_bytes(src.read_bytes())
        target=folder/'eda'/family
        target.mkdir(parents=True)
        facts=identity(family,copy)
        facts.update({k:None for k in ('saved','closedBoth','reopened','noManualEdits','textClear','silkClear')})
        facts.update({k:dict(items=None,errors=None,ratsnest=None) for k in ('first','second')})
        (target/'review.json').write_text(json.dumps(facts,indent=2)+'\n','utf8')
        print('ISOLATED_IMPORT',family,copy['file'])
    print('QUALITY_EXPORTS_MATCH release=false')


def gate(folder,k):
    check(k in NATIVE,'CASE')
    copy,src=evidence(folder)[k]
    root=folder/'eda'/k
    check(src.read_bytes()==(folder/'import96'/copy['file']).read_bytes(),'IMPORT_FILE')
    check((root/'notes.md').read_text('utf-8').strip(),'NOTES')
    check((root/'drc1.pdf').read_bytes()!=(root/'drc2.pdf').read_bytes(),'DUPLICATE_DRC')
    for key in ('schematic','pcb'):
        image=root/(key+'.png')
        check(image.stat().st_size>1024 and image.read_bytes()[:8]==bytes.fromhex('89504e470d0a1a0a'),'PNG '+key)
    native(src,root)
    for name in ('before','after'):
        grade=quality.assess(root/(name+'.epro2'))
        check(dict(grade,sha256=copy['sha256'])==copy['quality'],'REOPEN_GRADE')
    result=quality.acceptance(copy['quality'],strict((root/'review.json').read_bytes()),identity(k,copy))
    check(result=='RECORDS_MATCH_PENDING_VISUAL_REVIEW',result)
    print(k,result,'release=false')


if __name__=='__main__':
    try:
        folder=Path(sys.argv[1])
        cmd=sys.argv[2]
        if cmd=='catalog':
            out=catalog()
            folder.mkdir(exist_ok=True)
            with (folder/'scores.json').open('x',encoding='utf8') as f:
                json.dump(out,f,sort_keys=True,ensure_ascii=False,indent=2)
            print('CATALOG_MATCH 12 profiles, 2 below threshold release=false')
        elif cmd=='prepare':
            prepare(folder)
        else:
            gate(folder,cmd)
    except Exception as exc:
        print('BLOCKED',type(exc).__name__,str(exc)[:160],'release=false')
        sys.exit(2)
