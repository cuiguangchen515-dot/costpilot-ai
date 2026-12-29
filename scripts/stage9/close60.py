"""Replay pinned CP60 R1 and the independent tab supplement. Requires PyMuPDF."""
from pathlib import Path
import sys,io,json,zipfile,hashlib
from datetime import datetime,timezone,timedelta
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review60_r1 as previous

PIN='c461ce2d8f99d4abeb2f265e70422d5a1621090531dc6215d630a8af8290e9c2'
CN=timezone(timedelta(hours=8))
FILES=['01_before','02_closed','03_reopened','04_drc']

def close(original,supplement):
    result=previous.review(original)
    assert result['status']=='PARTIAL' and result['issuesEach']==result['airwiresEach']==0
    raw=supplement.read_bytes()
    if previous.sha(raw)!=PIN:raise ValueError('Expected the reviewed Muse_S60_R1_Tabs.zip')
    board=previous.BOARD
    states=[board+'.'+board,'开始页',board+'.'+board,board]
    frames={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        assert sorted(n for n in z.namelist() if not n.endswith('/'))==['s60r1-tabs/'+k+'.pdf' for k in FILES]
        for k,state in zip(FILES,states):
            data=z.read('s60r1-tabs/'+k+'.pdf')
            with pymupdf.open(stream=data,filetype='pdf') as doc:
                assert doc.metadata['title']==board+' | '+state+' | 嘉立创EDA(专业版) - V4.1.128'
                captured=datetime.strptime(doc.metadata['creationDate'],"D:%Y%m%d%H%M%S+00'00'").replace(tzinfo=timezone.utc).astimezone(CN).isoformat()
                s=''.join(''.join(page.get_text().split()) for page in doc)
                words=doc[0].get_text('words')
                y,=[w[1] for w in words if w[4]=='开始页']
                tab=any(abs(w[1]-y)<3 and w[4].startswith('CP60') for w in words)
                assert tab==(k!='02_closed')
                if k!='04_drc':assert board in s
                else:
                    assert all(t in s for t in ('网络(15)','飞线(0)','全部(0)','DRC检查完成，未发现问题检查项126项','检查时间2026-12-2809:34:55'))
                frames[k]=dict(captured=captured,sha256=previous.sha(data))
    t='2026-12-28T09:34:55+08:00'
    times=result['pcbCheckTimes']+[frames[x]['captured'] for x in FILES[:3]]+[t,frames['04_drc']['captured']]
    assert times==sorted(set(times))
    # These visual observations apply only to the exact four reviewed PDFs.
    return dict(board=board,status='PASS',scope='CP60 R1 G2 to G3, G3 native only',
        release=False,sourceSHA256=previous.PIN,tabsSHA256=PIN,frames=frames,
        visualReview=['SCH and PCB','Start only','SCH and PCB, SCH active','PCB active'],
        originalPCBChecks=result['pcbCheckTimes'],independentReopenCheck=t,checksEach=126,
        issuesEach=0,airwiresEach=0,parts=25,pins=55,nets=15,tracks=89,vias=19,
        boardQuote='INCOMPLETE',verifiedSavings=None,allowPurchase=False)

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:raise SystemExit('Supply Muse_return_S60_R1.zip Muse_S60_R1_Tabs.zip without -O')
    print(json.dumps(close(*map(Path,sys.argv[1:])),indent=2))
