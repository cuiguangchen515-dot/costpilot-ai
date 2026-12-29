"""S81 evidence index. Recheck source bytes and run the existing native verifier.
Display counts and times are human transcriptions, not OCR or fresh DRC results.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review81final as final

SHOTS = '398be029b1d53c92e87f4c453055d0e37328611895a7d188252258f7f63eb748'
PREFIX = 'costpilot-s81-shots/'


def inspect(kit, native, shots):
    if not __debug__ or sys.version_info < (3,11):
        raise SystemExit('Python 3.11+ without -O required')
    import io
    data = shots.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHOTS, 'Not the reviewed screenshot archive'
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        members = {i.filename.removeprefix(PREFIX):z.read(i) for i in z.infolist() if not i.is_dir()}
    assert len(members) == 7
    previous = final.audit(kit, native)
    assert previous == json.loads((HERE.parents[1]/'evidence99/review81final.json').read_bytes())
    result = {}
    for name,b in sorted(members.items()):
        info = {'sha256':final.digest(b)}
        if name.endswith('.pdf'):
            # These fixed Skia exports store the Info title in UTF-16BE.
            title = re.search(rb'/Title <FEFF([0-9A-F]+)>',b[:1024])
            assert title
            title = bytes.fromhex(title[1].decode()).decode('utf-16-be')
            assert title.startswith(previous['isolatedTitle']+' | ')
            assert title.endswith('V'+previous['structure']['editor'])
            info['title'] = title
            info['pages'] = b.count(b'/Type /Page\n')
            assert info['pages'] == 2
        elif name.endswith('.png'):
            assert b.startswith(b'\x89PNG\r\n\x1a\n')
            info['pixels'] = list(struct.unpack('>II',b[16:24]))
        result[name] = info
    assert previous['isolatedTitle'] in members['notes.md'].decode()
    return dict(stage='S81',version=previous['version'],release=False,
                candidate=previous['candidate'],nativeReturn=previous['reply'],shots=SHOTS,
                files=result,linkedNativeReplay=previous['structure']['model'],
                manualReadings={
                    'schematic_page_20261229.pdf':dict(page=1,time='09:47:04',fatal=0,errors=0,
                                                       warnings=0,infoLogEntries=2,ruleCount='UNKNOWN'),
                    'pcb_page_20261229.pdf':dict(page=1,time='09:49:44',checks=126,issues=0,nets=9,airwires=0),
                    'drc_evidence_20261229.pdf':dict(page=1,time='10:29:37',checks=126,issues=0,nets=9,
                                                     airwires=0,additionalRerun=True),
                    'windows_workbench_20261229.png':dict(version='V1.0 RC1',tabs=5,addressVisible=False)},
                date='2026-12-29',originalTwoRoundsFullyCaptured=False,
                closeReopenSequence='REPORTED_ONLY',windowsStopRestartSequence='REPORTED_ONLY',
                windowsCleanProfile='UNKNOWN',verifiedSavings=None,boardQuote='INCOMPLETE')


if __name__=='__main__':
    if len(sys.argv)!=4:
        raise SystemExit('review81shots.py CostPilot_S81_Local.zip Muse_return_S81_Final.zip Muse_return_S81_Shots.zip')
    print(json.dumps(inspect(*map(Path,sys.argv[1:])),indent=2,sort_keys=True,ensure_ascii=True))
