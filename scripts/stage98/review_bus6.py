"""Recheck a private S9.8 BUS6 return against the supplied reference. No EDA or uploads."""
import hashlib
import io
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]/'brain'), str(HERE/'bus6')]
import folder98 as f
import probe


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check(report, expected):
    for k,v in expected.items():
        f.need(k in report and type(report[k]) is type(v) and report[k] == v, 'FIELD_'+k)


def audit(archive, ref):
    original = f.read(archive)
    with zipfile.ZipFile(io.BytesIO(original)) as z:
        f.need(sorted(z.namelist())==['SHA256SUMS.txt','report.json'], 'CONTENTS')
        f.need(sum(i.file_size for i in z.infolist())<20000, 'SIZE')
        raw = z.read('report.json')
        f.need(z.read('SHA256SUMS.txt')==(digest(raw)+'  report.json\n').encode(), 'HASH')
        r = f.parse(raw.decode('utf-8'))
    check(r, dict(version='S9.8-BUS6.1',sample='CP98_BUS6',release=False,stage='done',
                  status='CLI_BUS6_SUMMARY_MATCH',summary='MATCH',connected=True,
                  versionMatch=True,invoke='RETURNED',gateway='NOT_RUN',folder='NOT_RUN',
                  nativeDRC='NOT_RUN',selection='NAMED',named=1,referenceSha256=probe.REFERENCE))
    f.need(type(r['visible']) is int and r['visible']>=1 and 'reason' not in r, 'SESSION')
    data = f.read(ref)
    f.need(digest(data)==probe.REFERENCE, 'REFERENCE')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        db=f.docs(z.read(f.single(n for n in z.namelist() if n.endswith('.epru'))))
    pcb=f.single(rows for (k,_),rows in db.items() if k=='PCB')
    sheets=[rows for (k,_),rows in db.items() if k=='SCH_PAGE']
    counts,sig,state=f.summarize(sheets,pcb)
    f.need(state=='FOLDER_READ', 'PCB')
    fields=dict(refs=sorted(sig['parts']),nets=sorted(sig['nets']),
                tracks=counts['tracks'],vias=counts['vias'])
    f.need(fields==probe.EXPECTED,'PROBE_BASELINE')
    sizes={k:len(v) if isinstance(v,list) else v for k,v in fields.items()}
    check(r['checks'],dict.fromkeys(sizes, True))
    check(r['counts'],sizes)
    return dict(archiveSHA256=digest(original),reportSHA256=digest(raw),referenceSHA256=digest(data),
                counts=sizes,status='CLI_BUS6_SUMMARY_REVIEWED', folder='NOT_RUN',
                gateway='NOT_RUN',nativeDRC='NOT_RUN',release=False)


if __name__=='__main__':
    import json
    if len(sys.argv)!=3:
        sys.exit('review_bus6.py RETURN_ZIP CP98_BUS6.epro2')
    try:
        print(json.dumps(audit(*map(Path,sys.argv[1:])),sort_keys=True,indent=2))
    except Exception as exc:
        print('BLOCKED',str(exc) if isinstance(exc,f.Stop) else type(exc).__name__,'release=false')
        sys.exit(2)
