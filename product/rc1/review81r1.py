"""Recheck the pinned S81 R1 archive, returned browser log and screenshots."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import zipfile

def digest(data):
    return hashlib.sha256(data).hexdigest()

def audit(kit,reply):
    if not __debug__ or sys.version_info < (3,11):
        raise SystemExit('Use Python 3.11+ without -O')
    h = digest(kit.read_bytes())
    rh = digest(reply.read_bytes())
    assert h == 'ab8e9540af0b2289e06b17ff44b34c5475355691c9c387ad0c075433a19da676'
    assert rh == '7298f525c225a079ce17564c83846c3ea74022b3ffeaca92c57c54664147c794'
    prefix = 'costpilot-s81r1-return/'
    with zipfile.ZipFile(reply) as z, zipfile.ZipFile(kit) as k, tempfile.TemporaryDirectory() as tmp:
        assert z.testzip() is None and k.testzip() is None
        got = {i.filename.removeprefix(prefix):z.read(i) for i in z.infolist() if not i.is_dir()}
        assert set(got) == {'notes.md','workbench.log','replay.log','shots/ui_schematic.png','shots/ui_pcb.png'}
        sums = {s[66:]:s[:64] for s in k.read('SHA256SUMS').decode().splitlines()}
        assert len(sums)==21 and set(sums)==set(k.namelist())-{'SHA256SUMS'}
        assert all(digest(k.read(n))==d for n,d in sums.items())
        notes = got['notes.md'].decode()
        assert all(x in notes for x in (h,sums['CostPilot_AI_v1.0_RC1_Windows.zip'],sums['exports/led.epro2'],'A、C 各记 NOT_RUN'))
        log = got['workbench.log'].decode()
        assert 'console/page errors=0' in log and 'qty=100' in log and ' = false' not in log
        frames = {}
        for key,name in [('原理图','ui_schematic.png'),('PCB','ui_pcb.png')]:
            image = got['shots/'+name]
            assert image[:8] == b'\x89PNG\r\n\x1a\n'
            w,ht = struct.unpack('>II',image[16:24])
            assert (w,ht)==(1440,1200)
            box, = [json.loads(line.split(' svg ')[1]) for line in log.splitlines() if line.startswith(key+' svg ')]
            assert box['vw']==w and box['vh']==ht
            for start,end,span,limit in [('left','right','w',w),('top','bottom','h',ht)]:
                assert 0<=box[start]<box[end]<=limit and box[start]+box[span]==box[end]
            frames[name]=box
        root=Path(tmp)
        k.extractall(root)
        with zipfile.ZipFile(root/'CostPilot_AI_v1.0_RC1_Windows.zip') as rc:
            rc.extractall(root)
        out=io.StringIO()
        sys.argv=['verify81.py',str(root/'CostPilot'),str(root/'exports')]
        with contextlib.redirect_stdout(out):
            runpy.run_path(str(root/'verify81.py'),run_name='__main__')
        assert out.getvalue().splitlines()==got['replay.log'].decode().splitlines()
        return dict(kit=h,reply=rh,members={n:digest(v) for n,v in got.items()},frames=frames,
                    replay='MATCH',windowsDoubleClick='NOT_RUN',freshNative='NOT_RUN',
                    manualReview='Both frames visible. U1 reference overlaps a trace in PCB preview. Small pin names.',
                    release=False)

if __name__ == '__main__':
    if len(sys.argv)!=3:
        raise SystemExit('review81r1.py CostPilot_S81_Muse_R1.zip Muse_return_S81_R1.zip')
    print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
