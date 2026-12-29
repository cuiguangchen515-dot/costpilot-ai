"""Replay the pinned R1 return with Python 3.11+ and PyMuPDF. No archive code runs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime,timezone,timedelta
import hashlib,json,zipfile,sys,contextlib,io,re
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check60

PIN='7bc8bcf968bac80da9d558b5d1a97133686e900c6f6ca560911fdc7a1fd5811f'
PREFIX='costpilot-s60r1-return/'
BOARD='CP60_SIGNAL_R1_G3'
def sha(data):return hashlib.sha256(data).hexdigest()

def review(path):
    raw=path.read_bytes()
    if sha(raw)!=PIN:raise ValueError('Use only the original Muse_return_S60_R1.zip')
    files={}
    with TemporaryDirectory() as td,zipfile.ZipFile(io.BytesIO(raw)) as z:
        root=Path(td)
        assert z.testzip() is None
        for i in z.infolist():
            if i.is_dir():continue
            assert i.filename.startswith(PREFIX)
            name=i.filename[len(PREFIX):]
            assert re.fullmatch('[a-zA-Z0-9_./-]+',name) and not name.startswith('/') and '..' not in name
            assert name not in files
            content=z.read(i)
            files[name]=sha(content)
            out=root/name
            out.parent.mkdir(exist_ok=True,parents=True)
            out.write_bytes(content)
        log=io.StringIO()
        with contextlib.redirect_stdout(log):
            assert check60.audit(root)
        a=check60.a
        pc=a.c.bridge.pcb_of(a.c.docs(root/'native/after.epro2'))
        vias=a.items(pc,'VIA')
        assert len(vias)==19 and len(a.items(pc,'LINE'))==89
        assert {(round(v['holeDiameter']*.0254,4),round(v['viaDiameter']*.0254,4)) for _,v in vias}=={(.52,.86)}
        quotes={}
        for g,n,total in [('G2',6,146400),('G3',7,142800)]:
            info=json.loads((root/('CP60_SIGNAL_R1_'+g+'.epro2.json')).read_bytes())['info']
            q=info['quote']
            assert q['boardQuote']=='INCOMPLETE' and q['verifiedSavings'] is None and not q['allowPurchase']
            assert len(q['missing'])==n and q['pricedSubtotal']==total and q['boards']==100
            assert info['changed']==(['R3'] if g=='G3' else [])
            quotes[g]=dict(sets=100,partialUSD=total/10000,missing=n)
        texts,captured={},{}
        for f in sorted((root/'native').glob('*.pdf')):
            with pymupdf.open(f) as pdf:
                assert pdf.metadata['title'].startswith(BOARD+' | ') and 'V4.1.128' in pdf.metadata['title']
                dt=datetime.strptime(pdf.metadata['creationDate'][:16], 'D:%Y%m%d%H%M%S')
                assert pdf.metadata['creationDate'][16:].startswith('+00')
                captured[f.stem]=dt.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=8))).isoformat()
                texts[f.stem]=''.join(''.join(pg.get_text().split()) for pg in pdf)
                if f.stem=='closed':
                    words=pdf[0].get_text('words')
                    tab_y=next(w[1] for w in words if w[4]=='开始页')
                    assert any(abs(w[1]-tab_y)<3 and w[4].startswith('CP60_') for w in words)
                    assert BOARD+' | '+BOARD+'.' in pdf.metadata['title']
        assert '完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0' in texts['schematic_drc']
        def drc(name):
            s=texts[name]
            assert all(x in s for x in ['网络(15)','飞线(0)','全部(0)','DRC检查完成，未发现问题检查项126项'])
            ts=re.search(r'检查时间(\d{4}-\d\d-\d\d)(\d\d:\d\d:\d\d)',s)
            return ts[1]+'T'+ts[2]+'+08:00'
        t1,t2=drc('drc1'),drc('drc_after')
        assert drc('reopened')==t1
        assert t1<=captured['drc1']<captured['closed']<captured['reopened']<t2<=captured['drc_after']
        return dict(status='PARTIAL',release=False,board=BOARD,inputSHA256=PIN,
                    native=log.getvalue().splitlines(),parts=25,pins=55,nets=15,tracks=89,vias=19,
                    schematicErrors=0,pcbCheckTimes=[t1,t2],checksEach=126,issuesEach=0,airwiresEach=0,
                    captured=captured,tabEvidence='SCHEMATIC_STILL_VISIBLE_IN_CLOSED_PDF',
                    missing='Independent evidence of closing both tabs and reopening both',
                    quotes=quotes,boardQuote='INCOMPLETE',files=files)

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:raise SystemExit('Supply Muse_return_S60_R1.zip without -O')
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
