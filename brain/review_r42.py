"""S9 R4.2 single-return review. No network, editor commands or automatic release."""
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile,BadZipFile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import core_tools as c
from read_copy import NAME,COPY,REFS,UID,SPEC
from folder98 import signature
from providers import strict


def check(ok,why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def desktop(d):
    check(d.get('status')=='REOPEN_DRC_CLEAN',d.get('reason') or 'NO_REOPEN')
    check(d.get('case')==NAME and d.get('version')=='S9.9-R4.2' and
          d.get('copySha256')==COPY and d.get('originalSha256')==REFS['BUS6'],'IDENTITY')
    check(d.get('stage')=='DONE' and d.get('release') is False and d.get('repour')=='NOT_RUN','SCOPE')
    samples=d['tabSamples']
    for field,active in [('openObserved',True),('closedObserved',False),('reopenedObserved',True)]:
        check(d[field] is True and 1<=len(samples[field])<=(1 if active else 5),'MISSING_TAB_SAMPLE')
        for v in samples[field]:
            check(type(v['trackedTabPresent']) is bool and type(v['pcbTabs']) is int
                  and v['pcbTabs']>=0,'BAD_TAB_SAMPLE')
        last=samples[field][-1]
        check(last['trackedTabPresent'] is active and last['pcbTabs']==int(active),'TAB_SEQUENCE')
    for key in ('before','after','confirm'):
        row=d[key]
        check(row['stable'] is True and row['passed'] is True and type(row['groups']) is int and
              row['groups']==0 and row['verdict']=='PASS','DRC_'+key)
        fill=row['fills']
        check(set(fill)=={str(x[0]) for x in SPEC} and all(type(n) is int and n>0 for n in fill.values())
              and fill==d['before']['fills'],'FILL_'+key)
    check(d['strict'] in ('MATCH','DIFF') and d['precision']['classification'] in
          ('EXACT','GRID_COMPATIBLE','DIMENSIONS_4DP','ALL_4DP'),'PRECISION')
    return dict(route='DESKTOP',reopen='REOPEN_DRC_CLEAN',strict=d['strict'],folder=d['folder'],
                precision=d['precision']['classification'],save='OPERATOR_CONFIRMATION_REQUIRED')


def web(files):
    png=['pcb.png']
    pdf=['drc1.pdf','drc2.pdf']
    for state in ('open','closed','reopened'):
        variants=[state+ext for ext in ('.png','.pdf') if state+ext in files]
        check(variants,'INCOMPLETE_WEB')
        check(len(variants)==1,'AMBIGUOUS_STATE')
        (png if variants[0].endswith('.png') else pdf).append(variants[0])
    need=png+pdf+['before.epro2','after.epro2','pcb.enet','schematic.enet','notes.md']
    check(all(k in files and files[k] for k in need),'INCOMPLETE_WEB')
    check(files['notes.md'].decode('utf-8-sig').strip(),'EMPTY_NOTES')
    for names,magic in [(png,bytes.fromhex('89504e470d0a1a0a')),(pdf,b'%PDF-')]:
        check(len(set(sha(files[n]) for n in names))==len(names),'DUPLICATE_SCREEN')
        check(all(len(files[n])>1024 and files[n].startswith(magic) for n in names),'MEDIA_FORMAT')
    return dict(web_records(files),reopen='PENDING_VISUAL_REVIEW')


def web_records(files):
    # Evidence of record consistency and evidence of a tab transition are separate.
    from collections import Counter
    def records(doc,skip_fill=False):
        return Counter((key,kind,uid,json.dumps(row,sort_keys=True)) for key,rows in doc.items()
                       for kind,uid,row in rows if not skip_fill or kind!='POURED')
    path=c.ROOT/'refs99'/(NAME+'.epro2')
    check(sha(path.read_bytes())==COPY,'REFERENCE')
    ref=c.docs(path)
    source=ref['PCB',UID]
    pins=c.pin_map(source)
    with TemporaryDirectory() as tmp:
        states=[]
        baseline=None
        for name in ('before','after'):
            p=Path(tmp)/(name+'.epro2')
            p.write_bytes(files[p.name])
            with ZipFile(p) as z:
                check(len(z.infolist())<=16 and sum(i.file_size for i in z.infolist())<=64000000,'PROJECT_SIZE')
            doc=c.docs(p)
            check(doc.keys()==ref.keys() and records(doc,True)==records(ref,True),'NON_FILL_DRIFT')
            now=records(doc)
            if baseline is None:
                baseline=now
            check(now==baseline,'REOPEN_RECORD_DRIFT')
            board=doc['PCB',UID]
            check(c.bridge.pcb_of(doc)==board and signature(board)==signature(source),'FIELD_DRIFT_'+name)
            check(c.pin_map(board)==pins,'PADS_'+name)
            ids={i for i,_ in c.items(board,'POUR')}
            fills={tuple(json.loads(i)):sum(1 for q in v['pourFill'] if q['fill'] and q['path'])
                   for i,v in c.items(board,'POURED')}
            check(len(ids)==5 and set(fills)=={('POURED',i) for i in ids} and all(fills.values()),'FILL_'+name)
            states.append(fills)
        check(states[0]==states[1],'REOPEN_FILL_CHANGED')
    projects=[]
    refs=c.attrs(source)
    for name in ('pcb.enet','schematic.enet'):
        net=strict(files[name])
        projects.append(net['projectId'])
        seen=set()
        got={}
        for part in net['components'].values():
            attr=part['props']
            ref=attr['Designator']
            check(ref in refs and ref not in seen,'REF')
            seen.add(ref)
            comp,base=refs[ref]
            check(all(attr[k]==comp['attrs'][k] for k in ('Unique ID','Channel ID')) and
                  all(attr[k]==base[k] for k in ('Device','Footprint','Nominal','Supplier')),'BINDINGS')
            for pin in part['pinInfoMap'].values():
                key=ref+'.'+pin['number']
                check(key not in got,'DUPLICATE_PIN')
                got[key]=pin['net']
        check(got==pins and seen==set(refs),'NETLIST')
    check(projects[0] and projects[0]==projects[1],'PROJECT_ID')
    return dict(route='WEB',records=sum(baseline.values()),vias=len(c.items(source,'VIA')),strict='DESKTOP_NOT_RUN',folder='NOT_RUN',
                pads=len(pins),zones=5,checks='Review tab sequence, notes, times, DRC and airwires manually')


def inspect_return(path):
    check(path.is_file() and not path.is_symlink() and path.stat().st_size<80000000,'INPUT')
    with ZipFile(path) as z:
        check(len(z.infolist())<=50 and sum(i.file_size for i in z.infolist())<=96000000,'ZIP_SIZE')
        files={}
        for i in z.infolist():
            if i.is_dir():continue
            n=PurePosixPath(i.filename).name
            check(n not in files and not (i.flag_bits&1),'DUPLICATE_OR_ENCRYPTED')
            files[n]=z.read(i)
    if 'report.json' in files:
        check(set(files)=={'report.json','SHA256SUMS.txt'} and
              files['SHA256SUMS.txt'].decode().strip()==sha(files['report.json'])+'  report.json','MANIFEST')
        result=desktop(strict(files['report.json']))
    else:
        result=web(files)
    return dict(result,sha256=sha(path.read_bytes()),release=False,realQuote='INCOMPLETE',verifiedSavingsCNY=None)



def replay_reviewed_web(path):
    """Replay this particular reviewed return. Never substitutes for the missing screens."""
    check(path.stat().st_size==1141088 and sha(path.read_bytes())==
          '9cac600a30d3abc1b664107a4bd9b64d24563e8847d57f1fe1d068dac9b53376','UNREVIEWED_WEB_ARCHIVE')
    with ZipFile(path) as z:
        files={n:z.read(n) for n in z.namelist()}
    result=web_records(files)
    missing=[n for n in ('open.png','closed.png','reopened.png') if n not in files]
    check(len(missing)==3,'TAB_EVIDENCE')
    notes=files['notes.md'].decode('utf-8-sig')
    for t in ('00:51:02','00:51:14'):
        check(t in notes,'NOTE_TIME')
    check(sha(files['drc1.pdf'])!=sha(files['drc2.pdf']),'DUPLICATE_DRC')
    return dict(result,archiveSha256=sha(path.read_bytes()),status='WEB_RECORDS_AND_DRC_MATCH',
                evidenceBundle='INCOMPLETE_WEB',missing=missing,reopen='OPERATOR_REPORTED',
                saveConfirmation='UNKNOWN',airwires='UNKNOWN',desktopPrevious='PCB_STILL_OPEN',
                nativeDRC=[dict(time='2026-12-23 '+t,items=126,problems=0) for t in ('00:51:02','00:51:14')],
                release=False,realQuote='INCOMPLETE',verifiedSavingsCNY=None,
                evidence={n:sha(v) for n,v in files.items()})

def reviewed_v2(path):
    """The visual verdict applies exclusively to the five PDFs reviewed on 2026-12-23."""
    result=inspect_return(path)
    check(result['sha256']=='dac11eb6451f323a070727d8194c36e8550fe4156c9d944ddbfbfc0344a54b89',
          'UNREVIEWED_WEB_ARCHIVE')
    with ZipFile(path) as z:
        evidence={n:sha(z.read(n)) for n in z.namelist()}
    result.pop('checks')
    return dict(result,case=NAME,version='V4.1.128',status='S9_FUNCTIONAL_COMPLETE',
                scope='WEB_R42_EXISTING_COPY',reopen='REOPEN_DRC_CLEAN',
                tabObservations=['07:51:34 PCB','07:51:55 SCH only','07:52:13 PCB'],
                nativeDRC=[dict(time='2026-12-23 '+t,items=126,problems=0) for t in ('07:52:31','07:52:55')],
                save='OPERATOR_REPORTED',saveConfirmation='UNKNOWN',airwires='UNKNOWN',
                repour='NOT_RUN',desktopPrevious='PCB_STILL_OPEN',evidence=evidence)


if __name__=='__main__':
    try:
        result=(reviewed_v2(Path(sys.argv[2])) if sys.argv[1]=='--reviewed-v2' else
                replay_reviewed_web(Path(sys.argv[2])) if sys.argv[1]=='--reviewed-web'
                else inspect_return(Path(sys.argv[1])))
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError,BadZipFile,RuntimeError) as exc:
        print('BLOCKED',str(exc)[:140],'release=false')
        sys.exit(2)
