"""Offline staging only. No upload, credentials, tagging or repository writes."""
import sys,json,csv,io,zipfile,hashlib,base64
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import make_wheel as mw

def stage(runtime,dest):
    meta=json.loads((runtime/'VERSION.json').read_bytes())
    if meta['release'] is not False or meta.get('live') is not False or '.dev' not in mw.VERSION:
        raise ValueError('Preview only')
    dest.mkdir(exist_ok=False,parents=True)
    wheel=mw.build(runtime,dest)
    with zipfile.ZipFile(wheel) as z:
        record,=[k for k in z.namelist() if k.endswith('.dist-info/RECORD')]
        rows=list(csv.reader(io.StringIO(z.read(record).decode())))
        mw.ensure(len(z.namelist())==len(set(z.namelist()))==len(rows))
        mw.ensure(set(z.namelist())=={r[0] for r in rows} and z.testzip() is None)
        for name,digest,size in rows:
            if name==record:
                mw.ensure(not digest and not size)
                continue
            raw=z.read(name)
            actual=base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip('=')
            mw.ensure(digest=='sha256='+actual and str(len(raw))==size)
        mw.ensure(b'costpilot = costpilot_ai.__main__:main' in z.read(record[:-6]+'entry_points.txt'))
        mw.ensure(('Version: '+mw.VERSION+'\n').encode() in z.read(record[:-6]+'METADATA'))
    info=dict(version=mw.VERSION,runtime=meta['version'],wheel=wheel.name,sha256=mw.sha(wheel.read_bytes()),
              verifiedRecordEntries=len(rows)-1,release=False,uploaded=False,merge=False,
              customerE2E='NOT_STARTED',verifiedSavings=None)
    (dest/'preview.json').write_text(json.dumps(info,indent=2),encoding='utf8')
    (dest/'SHA256SUMS').write_text(info['sha256']+'  '+wheel.name+'\n',encoding='ascii')
    print('WHEEL RECORD MATCH',len(rows)-1,'release=false uploaded=false')
if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('release_preview.py RUNTIME NEW_OUTPUT_DIR')
    stage(Path(sys.argv[1]),Path(sys.argv[2]))
