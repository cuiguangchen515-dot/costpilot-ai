"""Replay the reviewed S15 workbench downloads against the original frozen kit."""
import csv
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ('brain', 'scripts/stage9')]
from check_rc1_native import offline, need
from replay_muse12 import same_design
from replay_muse15 import KIT, PREFIX, sha
from channels14 import filters
import core_tools as c
import engineering as e

WB = '826a1c185259ac154d50e583ddaf7f28c449db22a3b76364ea5d97e4bba03053'


def check(kit, archive, tmp):
    need(kit.testzip() is None and archive.testzip() is None, 'CRC')
    files = [n for n in archive.namelist() if not n.endswith('/')]
    need(len(files) == len(set(files)) == 89, 'INVENTORY')
    logs = archive.read('workbench/fix-log.txt').decode()
    downloads = re.findall(r'DOWNLOAD (\S+) sha256=(\w+) bytes=(\d+)', logs)
    need(len(downloads) == 27 and {'workbench/'+n for n, _, _ in downloads} ==
         {n for n in files if n.endswith(('.csv', '.json', '.epro2'))}, 'DOWNLOADS')
    reports, projects, bom = {}, {}, {}
    for relative, digest, size in downloads:
        raw = archive.read('workbench/'+relative)
        need(sha(raw) == digest and len(raw) == int(size), 'LOG_HASH')
        name = Path(relative).parent.name
        if relative.endswith('.json'):
            r = reports[name] = json.loads(raw)
            need(r['version'] == 'S13-S15' and r['mode'] == 'mock' and r['release'] is False
                 and r['nativeDRC'] == 'NOT_RUN', 'MODE')
        elif relative.endswith('.csv'):
            bom[name] = list(csv.reader(raw.decode('utf-8-sig').splitlines()))[1:]
        else:
            p = projects[name] = tmp/relative
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
    need((len(reports), len(projects), len(bom)) == (11, 14, 2), 'COUNTS')
    def match(key, obj):
        p = projects[key]
        need(obj['file'] == p.name and obj['sha256'] == sha(p.read_bytes()), key)

    for key in ('V0', 'V1', 'V2', 'after-undo', 'invalid'):
        match('V0', reports[key]['project'])
    timeline = reports['invalid']['edit']['timeline']
    order = ['V0', 'V1', 'V2', 'restore-V0', 'restore-V2', 'undo-V1']
    for i, (key, state) in enumerate(zip(order, timeline, strict=True)):
        need(i == state['index'], 'VERSION')
        match(key, state)
        match(['V0', 'V1', 'V2', 'V0', 'V2', 'V1'][i], state)
    for key in ('V1', 'V2'):
        match(key, reports[key]['edit'])
    match('undo-V1', reports['invalid']['edit'])
    need(reports['invalid']['edit'] == reports['after-undo']['edit'] and
         '单位' in reports['invalid']['journal'][-1]['answer'], 'PARTIAL_WRITE')
    q0, q2 = [reports[k]['quote'] for k in ('V0','V2')]
    need(all(q['demo'] is True and q['count'] == 3 for q in (q0,q2)), 'QUOTE')
    change = q2['editQuote']
    need(change['sha256'] == timeline[2]['sha256'] and
         change['baseSha256'] == timeline[0]['sha256'], 'PRICE_SOURCE')
    need([e.metric(c.docs(projects[k]), 'RC')['value'] for k in order[:3]] ==
         [1061.033, 1061.033, 156.034], 'METRIC')
    need([r['totalCNY'] for r in q0['rows']] == ['6.00','12.00','15.00'] and
         [r['totalCNY'] for r in q2['rows']] == ['6.75','12.75','15.75'] and
         [r['deltaCNY'] for r in q2['rows']] == ['0.75']*3 and
         q2['rows'][1]['unboundRefs'] == ['J1','J2'] and
         reports['V0']['assessment']['realQuote'] == 'INCOMPLETE', 'DEMO_PRICE')
    bus = reports['after-extend']
    match('original', reports['original']['project'])
    match('original', bus['project'])
    match('original-recheck', bus['project'])
    for item in bus['copies']:
        need(item['source'] == bus['project']['sha256'], 'BUS_PARENT')
        match({'organize':'partition', 'compose':'node-copy'}[item['op']], item)
    for name, count in [('adc4',25), ('node6',42)]:
        a, b = [reports[name+'-'+key] for key in ('before-optimize','after-undo')]
        edit = a['edit']
        need(edit['version'] == 2 and b['edit']['version'] == 3 and
             b['edit']['timeline'][:3] == edit['timeline'], 'EDIT_ORDER')
        for response, text in zip(a['journal'][-3:], ['请指定通道','从小到大','单位'], strict=True):
            need(text in response['answer'], 'GUARD')
        opt, undo = name+'-optimized', name+'-after-undo'
        match(opt, b['copies'][0])
        need(b['copies'][0]['source'] == edit['sha256'], 'SOURCE')
        match(undo, b['edit'])
        match(undo, edit['timeline'][1])
        need(filters(c.docs(projects[opt])) == edit['graph']['filters'] and
             filters(c.docs(projects[undo])) == b['edit']['graph']['filters'], 'FILTERS')
        rows = bom[name+'-bom']
        need(len(rows) == count and all(row[-1] == edit['sha256'] for row in rows), 'BOM_SOURCE')
        need(sorted([row[0],row[2],row[3],row[4],row[5],row[7]] for row in rows) ==
             sorted([r[k] for k in ('ref','nominal','model','footprint','supplier','channel')]
                    for r in edit['graph']['materials']['rows']), 'BOM')
    samples = []
    for path in kit.namelist():
        if path.startswith(PREFIX+'samples15/') and path.endswith('.epro2'):
            p = tmp/Path(path).name
            p.write_bytes(kit.read(path))
            samples.append(p)
    matches = {}
    for key, p in projects.items():
        possible = [q for q in samples if q.stem.rsplit('_',1)[0] == p.stem.rsplit('_',1)[0]
                    and same_design(p, q)]
        need(len(possible) == 1, 'FROZEN_'+key)
        matches[key] = dict(file=p.name, sha256=sha(p.read_bytes()), frozen=possible[0].name)
    targets = json.loads(kit.read(PREFIX+'samples15/targets.json'))
    need({matches[k]['frozen'] for k in ('V1','partition','node6-optimized','adc4-optimized')} ==
         {t['file'] for t in targets}, 'NATIVE_LINK')
    return dict(workbenchSHA256=WB, kitSHA256=KIT, downloads=len(downloads),
                BOMrows=67, matches=matches, release=False, verifiedSavingsCNY=None,
                realQuote='INCOMPLETE', originalUnboundSearch='FAIL_ZERO_RESULTS',
                patchBrowser='NOT_RUN', differentSessionImage='step3/05-v2-tiers-scrolled.png')


if __name__ == '__main__':
    sys.addaudithook(offline)
    first, second = map(Path, sys.argv[1:])
    need(sha(first.read_bytes()) == KIT and sha(second.read_bytes()) == WB, 'INPUT_PAIR')
    with ZipFile(first) as kit, ZipFile(second) as archive, TemporaryDirectory() as tmp:
        result = check(kit, archive, Path(tmp))
    need(result == json.loads((ROOT/'evidence99/workbench15.json').read_bytes()), 'RECEIPT')
    print('MATCH 27 downloads / 14 projects / 67 BOM rows / 4 frozen native links')
    print('Original unbound search failed | patch browser pending | release=false')
