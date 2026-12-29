"""Reconcile two immutable S13–15 archives. PDF observations are human-reviewed."""
import hashlib
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / d) for d in ('brain', 'scripts/stage9')]
from check_rc1_native import offline, need
from edit_review import native
from replay_muse12 import same_design
import core_tools as c
import quality
import verify15

KIT = 'f41c6911f343bb031190779faafa36ad9972de73d71ace1810332ddf5be1b73e'
RETURN = '77e5554d36fcd463ff514b9bc55b0982cf6f013ba93d586152df90550d9634b5'
PREFIX = 'CostPilot_S13_S14_S15/'
ORDER = 'open.pdf before.epro2 closed.pdf reopened.pdf drc1.pdf drc2.pdf after.epro2 pcb.enet pcb.png schematic.enet schematic.png'.split()
# Applicable only to RETURN. Do not infer a DRC result from the presence of PDFs.
OBS = {'rc': ('13:24:00', '13:24:11'), 'bus': ('13:30:18', '13:30:30'),
       'node': ('13:36:40', '13:36:54'), 'adc': ('13:44:14', '13:44:32')}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(kit, ret, work):
    for z in (kit, ret):
        need(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None, 'ZIP')
    checks = kit.read(PREFIX+'SHA256SUMS.txt').decode().splitlines()
    need(len(checks) == 310 and len(kit.namelist()) == 311, 'MANIFEST')
    for line in checks:
        digest, name = line.split('  ', 1)
        raw = kit.read(PREFIX+name)
        need(sha(raw) == digest, 'KIT_FILE')
        if name.startswith('samples15/'):
            path = work/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    files = [n for n in ret.namelist() if not n.endswith('/')]
    need(len(files) == 63 and 'notes.md' in files, 'CONTENTS')
    mapping = {}
    for name in files:
        if name.startswith('offline/'):
            path = work/name
        elif name.startswith('native/'):
            seq = int(re.search(r'Z-(\d+)[.-]', name)[1])
            i, j = divmod(seq, len(ORDER))
            path = work/'native'/list(OBS)[i]/ORDER[j]
            need(Path(name).suffix == path.suffix, 'FORMAT')
        else:
            need(name == 'notes.md', 'UNEXPECTED')
            continue
        need(not path.exists() and work.resolve() in path.resolve().parents, 'PATH')
        path.parent.mkdir(parents=True, exist_ok=True)
        data = ret.read(name)
        path.write_bytes(data)
        if name.startswith('native/'):
            mapping[path.relative_to(work/'native').as_posix()] = dict(source=name, sha256=sha(data))
    need(len(mapping) == 44, 'NATIVE_COUNT')
    return mapping


def audit(work, mapping):
    source, run = work/'samples15', work/'offline'
    targets = json.loads((source/'targets.json').read_bytes())
    need(verify15.audit(source) == targets, 'TARGETS')
    results = verify15.audit(run)
    rows = []
    for target, result in zip(targets, results, strict=True):
        key = target['case']
        need(all(result[k] == target[k] for k in ('case', 'counts', 'score')), 'COUNTS')
        sample = source/key/target['file']
        folder = work/'native'/key
        expected, actual = [json.loads((p/key/'report.json').read_bytes()) for p in (source, run)]
        need(actual['browser'] == 'NOT_RUN', 'BROWSER_STATUS')
        pairs = {}
        for a, b in zip(actual['trace'], expected['trace'], strict=True):
            need(all(a.get(k) == b.get(k) for k in ('op', 'status', 'version')), 'TRACE')
            if a.get('file'):
                need(pairs.setdefault(a['file'], b['file']) == b['file'], 'VERSION')
        need(set(pairs) == {p.name for p in (run/key).glob('*.epro2')}, 'COVERAGE')
        for a, b in pairs.items():
            need(same_design(run/key/a, source/key/b), 'DESIGN_DIFFERENCE')
        if key == 'rc':
            price = [{k: r[k] for k in ('tier','previousCNY','totalCNY','deltaCNY')}
                     for r in actual['simulatedEdit']]
            need([r['deltaCNY'] for r in price] == ['0.75']*3, 'SIMULATED_ONLY')
        native(sample, folder)
        grade = quality.assess(folder/'after.epro2')
        need(not grade['issues'] and grade['score'] == target['score'], 'AFTER_GRADE')
        records = [sum(map(len, c.docs(folder/(label+'.epro2')).values()))
                   for label in ('before', 'after')]
        need(records[1]-records[0] == target['counts']['pours'], 'POURED')
        rows.append(dict(case=key, frozen=target['file'], sha256=target['sha256'],
                         counts=target['counts'], geometryScore=grade['score'], records=records,
                         traceSteps=len(actual['trace']), normalizedPairs=pairs,
                         dualNetlists='MATCH', nativeDesign='MATCH', airwires='UNKNOWN',
                         reviewedTabs=['open', 'closed', 'reopened'],
                         reviewedDRC=[dict(time=t, checked=126, issues=0) for t in OBS[key]]))
    need(sum(len(r['normalizedPairs']) for r in rows) == 14, 'PROJECTS')
    return dict(baseline='016a8f2380812cb45dfb037897e2679d4444f28a', kitSHA256=KIT,
                returnSHA256=RETURN, manifestFiles=310, date='2026-12-23',
                drcSource='Manual review of the 20 UI pages bound to this exact return archive',
                nativeWebReported='V4.1.128', projects=rows, simulatedThreeSetsRC=price,
                browserClicks='MISSING_EVIDENCE', realQuote='INCOMPLETE',
                verifiedSavingsCNY=None, release=False, files=mapping)


def main():
    sys.addaudithook(offline)
    kit, ret = map(Path, sys.argv[1:])
    need(sha(kit.read_bytes()) == KIT and sha(ret.read_bytes()) == RETURN, 'ARCHIVE_SHA256')
    with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(kit) as k, zipfile.ZipFile(ret) as r:
        work = Path(d)
        receipt = audit(work, unpack(k, r, work))
    reference = ROOT/'evidence99/muse15.json'
    need(receipt == json.loads(reference.read_bytes()), 'RECEIPT')
    print('MATCH 310 files / 50 steps / 14 designs / 4 native projects')
    print('DRC manual review only | browser=MISSING_EVIDENCE | realQuote=INCOMPLETE | release=false')


if __name__ == '__main__':
    main()
