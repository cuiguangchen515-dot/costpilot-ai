"""Recheck the pinned Muse S78 return. No browser activity or network required."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check78

PIN = 'f67c42f52d25e2df31fef4ff6cf23224ae586bddabae89b55c5b379a656b9979'
EXPORTS = {'adc.epro2','adc.json','led.epro2','led.csv','led.json','led-design.json',
           'reopened.epro2','reopened.json','led200.epro2','led200.json'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def review(path):
    if not __debug__ or path.stat().st_size!=3462369 or sha(path.read_bytes())!=PIN:
        raise ValueError('Use the original Muse_return_S78.zip without -O')
    with zipfile.ZipFile(path) as z, TemporaryDirectory() as tmp:
        prefix = 'costpilot-s78-return/'
        files = [i.filename for i in z.infolist() if not i.is_dir()]
        assert z.testzip() is None and len(files)==len(set(files))==40
        def read(name):
            return z.read(prefix+name)
        hashes = {}
        for name in sorted(EXPORTS):
            data = read('exports/'+name)
            (Path(tmp)/name).write_bytes(data)
            hashes[name] = sha(data)
        output = io.StringIO()
        with redirect_stdout(output):
            check78.verify(Path(tmp))
        assert output.getvalue().splitlines()==read('check.log').decode().splitlines()
        history = json.loads((ROOT/'evidence99/close63.json').read_bytes())
        assert history['quotes']['LED_100']['sha256']==hashes['led.epro2']
        assert history['quotes']['ADC_100']['sha256']==hashes['adc.epro2']
        assert hashes['led.json']==hashes['reopened.json']
        assert hashes['led.epro2']==hashes['reopened.epro2']==hashes['led200.epro2']
        led = json.loads(read('exports/led.json'))
        picked = next(v for v in led['report']['options'] if v['id']==led['selected'])
        assert picked['delta']==-8300 and picked['changes']=={'C2846678':'C6119883'}
        logs = {k:read(k+'.log').decode() for k in ('test','legacy','workbench')}
        for k in ('test','legacy'):
            assert logs[k].startswith('MATCH 102 files | release=false')
            assert not re.search('Traceback|FAIL|AssertionError',logs[k])
        assert re.findall(r'^(S[\d/-]+) MATCH',logs['test'],re.M)==['S76','S77','S78']
        assert 'S75 R1 MATCH' in logs['legacy'] and 'live calls 0' in logs['legacy']
        assert set(re.findall(r'^(S[\d/-]+) MATCH',logs['legacy'],re.M))=={
            'S64','S65','S66','S67','S68/69','S70','S71','S72','S73-75'}
        work = logs['workbench']
        assert len(re.findall('^PASS ',work,re.M))==26 and 'SUMMARY 26 / 26' in work
        downloads = re.findall(r'^DOWNLOAD .*? -> (\S+) \S+ (\d+)$',work,re.M)
        assert len(downloads)==10 and {x for x,n in downloads}==EXPORTS
        assert all(len(read('exports/'+x))==int(n) for x,n in downloads)
        assert 'COMPARE QTY' in work and '报告套数与当前套数不同' in work
        assert 'NOT FOUND BUTTON PCB' in work and 'SELECT NOT FOUND V33' in work
        assert work.index('STEP6 RERUN')>work.index('SUMMARY 26 / 26')
        assert 'bbox [167,721,1106,779]' in work and 'NOT_RUN' in read('notes.md').decode()
        frames = {}
        for name in files:
            if not name.endswith('.png'):
                continue
            data=z.read(name)
            num = int(Path(name).name[:2])
            assert data[:8]==b'\x89PNG\r\n\x1a\n'
            assert struct.unpack('>II',data[16:24])==((390,844) if num in (12,13) else (1440,1000))
            frames[num]=sha(data)
        assert sorted(frames)==list(range(1,26))
        assert len(set(frames.values()))==24 and frames[18]==frames[19]
        return dict(stage='S76-S78', status='EXPORTS_MATCH_VISUAL_R1_PENDING', release=False,
                    build='1d750cfe9c30fec017fab3cb5d24bcce5b89c9ec', returnSHA256=PIN,
                    exports=hashes, files=len(files), localReplay='CHECK_LOG_MATCH',
                    museTest='MATCH', museLegacy='MATCH', reportedPasses=26,
                    layoutFirstAttempt='CONTROLS_NOT_READY', layoutRerun='MATCH',
                    reportedCanvas=[167,721,1106,779], screenshots=25, distinctScreenshots=24,
                    missingVisual=['U1.3_PA2_8x','U1.3_pad_8x','REPORT_COUNT_200'],
                    duplicate=[18,19], referenceDeltaUSD10000=picked['delta'],
                    verifiedSavings=None, boardQuote='INCOMPLETE', liveDeepSeek='NOT_RUN',
                    historicalS63Inputs='BYTE_MATCH', newNativeDRC='NOT_RUN')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('review78.py Muse_return_S78.zip')
    result = review(Path(sys.argv[1]))
    assert result==json.loads((ROOT/'evidence99/review78.json').read_bytes())
    print('S78 EXPORTS + MUSE LOGS MATCH | 25 PNG / 24 distinct | R1 visual pending | release=false')
