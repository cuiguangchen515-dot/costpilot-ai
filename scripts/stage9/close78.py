"""Verify both original S78 archives, including the R1 viewport evidence."""
import ast
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from review78 import review, sha

R1 = '7d44aa083d3ab82e4fa6731af1f347159c9956ed33766965996ce2430c36eb0b'


def verify(first,second):
    if not __debug__ or sha(second.read_bytes())!=R1:
        raise ValueError('Expected the original Muse_return_S78_R1.zip without -O')
    previous = review(first)
    assert previous==json.loads((ROOT/'evidence99/review78.json').read_bytes())
    with zipfile.ZipFile(second) as z:
        assert z.testzip() is None and len([i for i in z.infolist() if not i.is_dir()])==8
        def read(name):
            return z.read('costpilot-s78r1-return/'+name)
        assert read('verify.log').strip()==b'MATCH 104 files | release=false'
        assert b'offline | release=false' in read('server.log')
        data=json.loads(read('result.json'))
        assert data['pin_state']['aria']=='true' and data['errors']==[]
        notes=read('notes.md').decode()
        log=read('workbench.log').decode()
        assert '未滚内层画布、未点重新定位' in notes and '重截 A/B' in notes
        for s in ['header S78 present: True','import led.epro2: True','U1.3 · 引脚 PA2 · 焊盘中心 (18.3, 15.635) mm',
                  'C 200套 title present: True','报告套数与当前套数不同，请核对套数。',
                  '未写入旧报告，当前工程和核价结果未变。','console/page errors: []']:
            assert s in log,s
        images={}
        offsets={}
        for name in 'ABC':
            f=read('shots/'+name+'.png')
            assert f.startswith(b'\x89PNG\r\n\x1a\n')
            assert struct.unpack('>II',f[16:24])==((1440,1000) if name=='C' else (390,844))
            images[name]=sha(f)
            if name=='C':
                continue
            before,after=[ast.literal_eval(re.search(name+' container '+key+r' (\{.*?\})',log)[1])
                          for key in ('before','after external scroll')]
            assert all(before[k]==after[k] for k in ('x','w','h','sl','st'))
            assert 0<after['y']<844-after['h'] and after['x']+after['w']<=390
            offsets[name]=[after['sl'],after['st']]
        assert len(set(images.values()))==3
    return dict(status='S76_S78_OFFLINE_MUSE_PASS',release=False,original=previous['returnSHA256'],
                r1=R1,shots=images,internalScrollOffsets=offsets,retaken=['A','B'],
                visualReview='docs/S78_CLOSEOUT.md',newNativeDRC='NOT_RUN',liveDeepSeek='NOT_RUN',
                verifiedSavings=None,boardQuote='INCOMPLETE')


if __name__=='__main__':
    if len(sys.argv)!=3 or not __debug__:
        raise SystemExit('close78.py Muse_return_S78.zip Muse_return_S78_R1.zip')
    assert verify(*map(Path,sys.argv[1:]))==json.loads((ROOT/'evidence99/close78.json').read_bytes())
    print('S78 MATCH | exports, legacy, A/B and count mismatch | release=false')
