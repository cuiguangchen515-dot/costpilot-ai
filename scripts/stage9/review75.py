"""Review the original S75 return. R1 visual acceptance is a separate result."""
import sys
from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import hashlib
import json
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check75

PIN = '9a3303dc94211950ffe2019afdcc08bdf6b163ec2a09b2fc57104edb8f1db846'


def review(source):
    if not __debug__ or source.stat().st_size != 7125790 or hashlib.sha256(source.read_bytes()).hexdigest() != PIN:
        raise ValueError('Expected the original Muse_return_S75.zip and Python without -O')
    with zipfile.ZipFile(source) as z, tempfile.TemporaryDirectory() as tmp:
        def read(k):
            return z.read('costpilot-s75-return/' + k)

        assert not z.testzip()
        files = [i.filename for i in z.infolist() if not i.is_dir()]
        assert len(set(files)) == len(files) == 36
        log = read('workbench.log').decode()
        shots = re.findall(r'^SHOT (\w+)', log, re.M)
        assert [int(x[:2]) for x in shots] == list(range(1,27))
        frames = [read('shots/'+s+'.png') for s in shots]
        assert len(set(frames)) == 26 and all(b.startswith(b'\x89PNG\r\n\x1a\n') for b in frames)
        assert len(re.findall('^PASS ',log,re.M)) == 51 and log.strip().endswith('FAILS []\nWORKBENCH ALL PASS')
        assert 'S73-75 MATCH | 6 designs | 220 pin/pad pairs | 6 reopens | release=false' in read('test.log').decode()
        assert 'FOCUS after return TEXTAREA 布局指令 val=改为四层板' in log
        assert 'PASS B selection retained ADC_IN' in log
        assert 'PASS B U1.3 now LED_IO' in log and 'PASS C R3 20k after gain3' in log
        assert 'PASS IN2 V33 4 seg' in log and 'PASS BOTTOM V33 0 seg' in log
        assert log.count('SCROLL SVG TEXT PA2') == 2
        errors = read('serve.log').decode()
        project_sha = {}
        for key in ('two','inspected','four','led','gain3'):
            data = read('exports/'+key+'.epro2')
            project_sha[key] = hashlib.sha256(data).hexdigest()
            (Path(tmp)/(key+'.epro2')).write_bytes(data)
        output = StringIO()
        with redirect_stdout(output):
            check75.verify(Path(tmp))
        assert output.getvalue().splitlines() == read('check.log').decode().splitlines()
        return dict(status='CORE_MATCH_R1_VISUAL_PENDING', release=False, returnSHA256=PIN,
                    originalCommit='41785cf7b17b8926d5b516ad350bccaff1f91032',
                    files=len(files), screenshots=len(frames), browserLogPasses=51, projects=project_sha,
                    brokenPipe=errors.count('BrokenPipeError:'), http404=log.count('404 (Not Found)'),
                    manuallyScrolled=[3,13], reviewFrames=[4,10,11], newNativeDRC='NOT_RUN')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('review75.py Muse_return_S75.zip')
    record = review(Path(sys.argv[1]))
    assert record == json.loads((ROOT/'evidence99/review75.json').read_bytes())
    print('S75 RETURN MATCH | 51 logged passes | 26 screenshots | 5 exports | R1 browser pending')
