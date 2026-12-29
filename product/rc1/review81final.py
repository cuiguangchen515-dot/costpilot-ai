"""Reproduce the S81 Final review from the unmodified local kit and return ZIP."""
import contextlib
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import zipfile

KIT = '03d0d63f345947333741b206f0ee42681a0194e0190168ef426f7a3640db4bdf'
FINAL = '32f08ce1b9bc0c05037ef7c823774aff38d5e78140b89b1df34d88ecd0363df1'
RC = 'CostPilot_AI_v1.0_RC1_Windows.zip'
TITLE = 'CP63_MCU_LED'
ISOLATED = 'CP63_MCU_LED_S81_20261229_0945'
ROOT = 'costpilot-s81-final-return/'
NATIVE = ['after.epro2','schematic.enet','pcb.enet']


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_board(data, name):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
        assert [n for n in z.namelist() if n.endswith('.epru')] == [name+'.epru']
        meta = json.loads(z.read('project2.json'))
        assert meta.pop('title') == name
        raw = z.read(name+'.epru')
    model, headers, fills = [], [], []
    for line in raw.splitlines():
        head, body = line.split(b'||',1)
        header, value = json.loads(head), json.loads(body.removesuffix(b'|'))
        if header['type']=='DOCHEAD':
            headers.append(value)
            model.append(('DOCHEAD',value['docType'],value['uuid']))
        elif header['type']=='POURED':
            fills.append((header['id'],value))
        else:
            model.append((header['type'],header.get('id'),value))
    return meta, model, headers, fills


def compare(before, after):
    meta, model, heads, old = read_board(before,TITLE)
    saved, updated, headers, fills = read_board(after,ISOLATED)
    assert saved == meta and model == updated, 'Project or design content changed'
    assert not old and len(fills)==2 and all(row['pourFill'] for _,row in fills)
    assert len(headers)==len(heads)
    changed=set()
    for first,last in zip(heads,headers):
        diff={k for k in first.keys()|last.keys() if k not in first or k not in last or first[k]!=last[k]}
        assert diff <= ({'client','user','updateTime','version'} if first['docType']=='PCB' else {'client'})
        changed.update(diff)
    pcb, = [h for h in headers if h['docType']=='PCB']
    time=datetime.fromtimestamp(pcb['updateTime']/1000,timezone(timedelta(hours=8))).isoformat()
    return dict(editor=meta['editorVersion'],pcbSaved=time,documents=len(headers),
                comparedRecords=len(model)-len(headers),changedHeaderFields=sorted(changed),
                fillsAdded=len(fills),model='MATCH')


def legacy_copy(raw, dest):
    # Strict original validator requires the pre-import title. Work only on an
    # ephemeral duplicate after comparing the raw return. Preserve every EPRU byte.
    with zipfile.ZipFile(io.BytesIO(raw)) as src, zipfile.ZipFile(dest,'x') as out:
        for n in src.namelist():
            data=src.read(n)
            if n=='project2.json':
                assert data.count(ISOLATED.encode())==1
                data=data.replace(ISOLATED.encode(),TITLE.encode())
            out.writestr(TITLE+'.epru' if n==ISOLATED+'.epru' else n,data)
    with zipfile.ZipFile(io.BytesIO(raw)) as src, zipfile.ZipFile(dest) as tmp:
        assert src.read(ISOLATED+'.epru') == tmp.read(TITLE+'.epru')


def audit(kit, reply):
    if not __debug__ or sys.version_info<(3,11):
        raise SystemExit('Python 3.11+ without -O required')
    first,second=kit.read_bytes(),reply.read_bytes()
    assert digest(first)==KIT and digest(second)==FINAL, 'Wrong S81 inputs'
    with zipfile.ZipFile(io.BytesIO(first)) as k, zipfile.ZipFile(io.BytesIO(second)) as z, TemporaryDirectory() as temp:
        assert k.testzip() is None and z.testzip() is None
        sums={s[66:]:s[:64] for s in k.read('SHA256SUMS').decode().splitlines()}
        assert len(sums)==24 and all(digest(k.read(n))==h for n,h in sums.items())
        files={n[len(ROOT):]:z.read(n) for n in z.namelist() if not n.endswith('/')}
        assert set(files)=={'notes.md',*('native/'+n for n in NATIVE)}
        notes=files['notes.md'].decode()
        assert sums['exports/led.epro2'] in notes and ISOLATED in notes
        assert notes.count('126 项 0 问题，9 网 0 飞线')==2 and 'ERR_CONNECTION_REFUSED' in notes
        raw=files['native/after.epro2']
        board=compare(k.read('exports/led.epro2'),raw)
        nets=[json.loads(files['native/'+s+'.enet']) for s in ('schematic','pcb')]
        assert nets[0]['projectId']==nets[1]['projectId'] and nets[0]['projectId']
        def pins(obj):
            assert len(obj['components'])==11
            return {c['props']['Designator']+'.'+i:rec['net']
                    for c in obj['components'].values() for i,rec in c['pinInfoMap'].items()}
        pairs=pins(nets[0])
        assert pairs==pins(nets[1]) and len(pairs)==28 and len(set(pairs.values()))==9
        led={'U1.3':'LED_IO','R3.2':'LED_IO','R3.1':'LED_A','D1.2':'LED_A','D1.1':'GND'}
        assert led.items()<=pairs.items()
        work=Path(temp)
        k.extractall(work)
        with zipfile.ZipFile(work/RC) as rc:
            rc.extractall(work)
        native=work/'native'
        native.mkdir()
        for n in NATIVE[1:]:
            (native/n).write_bytes(files['native/'+n])
        legacy_copy(raw,native/'after.epro2')
        log=io.StringIO()
        sys.argv=['verify81.py',str(work/'CostPilot'),str(work/'exports'),str(native)]
        with contextlib.redirect_stdout(log):
            runpy.run_path(str(work/'verify81.py'),run_name='__main__')
        assert 'RC1 NATIVE STRUCTURE MATCH' in log.getvalue() and 'RC1 EXPORT CHECK MATCH' in log.getvalue()
        return dict(stage='S81',release=False,version='1.0.0-rc.1',kit=KIT,reply=FINAL,candidate=sums[RC],
                    led=sums['exports/led.epro2'],isolatedTitle=ISOLATED,structure=board,
                    enet=dict(sameProject=True,components=11,pins=28,nets=9,ledPath=led),
                    hashes={k:digest(v) for k,v in files.items()},replay=log.getvalue().splitlines(),
                    witnessOnly=dict(windows='START_STOP_RESTART_REPORTED_PASS',cleanUser='UNKNOWN',
                                     schematicIssues=0,schematicCheckCount='UNKNOWN',
                                     pcbChecks=[126,126],pcbIssues=[0,0],airwires=[0,0],reopenedBoth=True),
                    screenshotsProvided=0,independentProcessReview='INCOMPLETE',
                    verifiedSavings=None,boardQuote='INCOMPLETE')


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('review81final.py CostPilot_S81_Local.zip Muse_return_S81_Final.zip')
    print(json.dumps(audit(*map(Path,sys.argv[1:])),sort_keys=True,indent=2))
