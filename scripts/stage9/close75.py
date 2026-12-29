"""Check the two pinned Muse returns. Visual sign-off is in docs/S75_CLOSEOUT.md."""
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
import layout66
import review75

PIN = '5f55ac8810f86b33f0dcc71604b3889855c248b0db332c181f5fff6b936c959f'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(path, samples):
    if not __debug__:
        raise RuntimeError('Do not use -O')
    prior = json.loads((ROOT/'evidence99/review75.json').read_bytes())
    assert prior['returnSHA256'] == review75.PIN and prior['release'] is False
    assert sha(path.read_bytes()) == PIN, 'Expected original Muse_return_S75_R1.zip'
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None and sum(not i.is_dir() for i in z.infolist()) == 15
        def read(name):
            return z.read('costpilot-s75r1-return/'+name)
        assert read('verify.log').strip() == b'MATCH 99 files | release=false'
        assert read('response75.log').strip() == (
            b'S75 R1 MATCH | 6 simulated write disconnects | 3 local asset responses | no sockets')
        server = read('server.log').decode()
        assert 'release=false' in server
        assert not re.search('404|BrokenPipe|Traceback|RESPONSE_DISCONNECTED', server)
        log = read('workbench.log').decode()
        assert 'header S75 R1 present: True' in log and log.strip().endswith('console: []')
        assert '未滚动内层画布' in read('notes.md').decode()
        pos = 0
        for event in ['samples/two.epro2','click U1.3 · LED_IO True','click 4× True',
                      'shot A_', 'click PCB True','shot B_', 'click 原理图 True',
                      'click 8× True','shot C_','click PCB True','shot D_','shot D2_',
                      'click 重新定位 True','shot D3_', 'samples/four.epro2',
                      'click 适配 True','shot E_','click layer 内层 2','shot F_',
                      'click layer 底层','shot G_']:
            pos = log.index(event, pos) + len(event)
        shots = re.findall(r'^shot (\w+) (\d+)$', log, re.M)
        assert len(shots) == 9
        hashes = {}
        for name, size in shots:
            key = name.split('_')[0]
            frame = read('shots/'+name+'.png')
            dims = (390,844) if key in ('C','D','D2','D3') else (1440,1000)
            assert len(frame) == int(size) and frame.startswith(b'\x89PNG\r\n\x1a\n')
            assert struct.unpack('>II',frame[16:24]) == dims
            hashes[key] = sha(frame)
        assert hashes['D'] == hashes['D3'] != hashes['D2'] and len(set(hashes.values())) == 8
        assert read('measure.log').decode().splitlines() == [
            layer+' canvas 1106x779 scroll 1106x779 svg -1 -1 44 31 1106x779'
            for layer in ('all','内层 2','底层')]
    def recover(key):
        raw = (samples/(key+'.epro2')).read_bytes()
        assert sha(raw) == prior['projects'][key]
        return layout66.recover(base64.b64encode(raw).decode(),100)
    two = recover('two')
    pin = next(v for v in two['diagram']['terminals'] if v[0]=='U1.3')
    pad = next(v for v in two['geometry']['pads'] if v[0]=='U1.3')
    assert pin[4]=='PA2' and pin[1]==pad[1]=='LED_IO' and pad[2:4]==[18.3,15.635]
    # Approximate CSS pixels from the rounded scroll metrics and board viewBox.
    metrics = re.search(r'iv75-pcb (\d+)x(\d+) scroll (\d+)x(\d+) pos (\d+),(\d+)',log)
    w,h,sw,sh,x,y = map(int, metrics.groups())
    offset = [round((pad[2]+1)*sw/44-x-w/2,3),round((pad[3]+1)*sh/31-y-h/2,3)]
    assert max(map(abs,offset)) < 1
    four = recover('four')['geometry']
    lines = [v for v in four['lines'] if v[5]=='V33']
    counts = [len(lines),sum(v[6]==16 for v in lines),sum(v[6]==2 for v in lines)]
    vias = sum(v[3]=='V33' for v in four['vias'])
    pads = sum(v[1]=='V33' for v in four['pads'])
    length = round(sum(math.hypot(v[2]-v[0],v[3]-v[1]) for v in lines),2)
    assert (counts,vias,pads,length) == ([11,4,0],3,6,54.45)
    assert '全部层合计 · 6 个焊盘 · 11 段走线 · 54.45 mm · 3 个过孔' in log
    for n in counts[1:]:
        assert f'当前视图 · V33 · {n} 段走线 · 3 个过孔' in log
    return dict(status='S73_S75_MUSE_R1_MATCH', release=False, firstReturn=prior['returnSHA256'],
                r1Return=PIN, testedCommit='aa732c647efa03a6ac33c496070a41e40aafe96d',
                browser=log.splitlines()[0], screenshotSHA256=hashes, relocationIdentical=True,
                focus=['U1.3',pin[4],pin[1]], padMM=pad[2:4], estimatedCanvasOffsetPx=offset,
                canvasPx=[1106,779], viewBox=[-1,-1,44,31], v33AllInner2Bottom=counts,
                v33Vias=vias, v33Pads=pads, v33LengthMM=length, visualReview='docs/S75_CLOSEOUT.md',
                newNativeDRC='NOT_RUN', liveDeepSeek='NOT_RUN')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('close75.py Muse_return_S75.zip Muse_return_S75_R1.zip')
    from tempfile import TemporaryDirectory
    original = Path(sys.argv[1])
    assert review75.review(original) == json.loads((ROOT/'evidence99/review75.json').read_bytes())
    with TemporaryDirectory() as temp, zipfile.ZipFile(original) as src:
        for key in ('two.epro2','four.epro2'):
            raw = src.read('costpilot-s75-return/exports/'+key)
            if (ROOT/'samples').is_dir():
                assert (ROOT/'samples'/key).read_bytes() == raw
            (Path(temp)/key).write_bytes(raw)
        assert check(Path(sys.argv[2]), Path(temp)) == json.loads((ROOT/'evidence99/close75.json').read_bytes())
    print('S75 MATCH | original + R1 | 9 R1 screenshots | U1.3 | V33 11/4/0 | release=false')
