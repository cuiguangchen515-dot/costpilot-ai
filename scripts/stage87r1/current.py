"""S8.7 supplemental exports only. Never re-label the earlier run as complete."""
import json, sys, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'stage87'))
from check87 import (CASES, check, read, sha, title, docs, sheet, geometry, expected,
                     check_symbols, attrs, delta, pcb_of, parts, net_profile, compare,
                     fingerprint, bom, unique)
from gate import xlsx

MATCH = 'CURRENT_FILES_MATCH_HISTORY_INCOMPLETE'


def group(root, folder, name, entry):
    plan = root / 'proof' / name / 'routes.json'
    check(sha(plan) == entry['routesSHA'], 'PLAN_HASH')
    d = read(plan)
    refs = entry['bindings']
    board = d['board']
    want = expected(board)
    report = dict(case=name, decision='BLOCKED', issues=[], files={},
                  nativeDRC='UNKNOWN', originalGate='BLOCKED', release=False)
    issues = report['issues']

    def run(label, action):
        try:
            report[label] = action()
            return True
        except Exception as err:
            issues.append(label + ' ' + type(err).__name__ + ' ' + str(err)[:160])
            return False

    def require(p):
        check(p.is_file() and not p.is_symlink(), 'MISSING_OR_LINK ' + p.name)
        check(0 < p.stat().st_size < 32000000, 'EMPTY_OR_OVERSIZE')
        report['files'][p.name] = sha(p)

    project = folder / 'current.epro2'
    net = folder / 'schematic.enet'
    bill = folder / 'bom.xlsx'

    def native():
        require(project)
        with zipfile.ZipFile(project) as z:
            names = z.namelist()
            check(not any(k.endswith(('.GTL', '.GBL', 'FlyingProbeTesting.json')) for k in names),
                  'GERBER_INSTEAD_OF_PROJECT')
            check(len(names) == len(set(names)) and 'project2.json' in names
                  and sum(k.endswith('.epru') for k in names) == 1, 'NOT_ONE_NATIVE_PROJECT')
            check(sum(i.file_size for i in z.infolist()) <= 64000000 and z.testzip() is None, 'PROJECT_ZIP')
        check(sha(project) != entry['sha256'], 'ORIGINAL_INPUT')
        actual = title(project)
        report['title'] = actual
        check(actual == entry['expectedTitle'], 'WRONG_TITLE')
        return 'NATIVE_CONTAINER'

    def source():
        require(net)
        state = net_profile(net)
        report['enetProfile'] = state
        report['sameRecordedProjectId'] = fingerprint(net) == entry['projectHash']
        check(state['profile'] == 'SCH_FIELDS_PRESENT', 'NEED_SCH_PAGE ' + state['profile'])
        check(report['sameRecordedProjectId'], 'PROJECT_ID_MISMATCH')
        data = read(net)
        check(set(data['designRule']['netRule']) == set(want.values()), 'ENET_NETS')
        check(all(uid and uid == v['props']['Unique ID'] for uid, v in data['components'].items()), 'UID')
        en = parts(net)
        check(set(en) == set(refs), 'ENET_REFS')
        for ref, row in en.items():
            for k, v in refs[ref].items():
                check(row.get(k) == v, 'SOURCE_DRIFT ' + ref + ' ' + k)
            check(row.get('Add into BOM') == row.get('Convert to PCB') == 'yes', 'FLAGS ' + ref)
        pins = unique((v['props']['Designator'] + '.' + k, p['net'])
                      for v in data['components'].values() for k, p in v['pinInfoMap'].items())
        check(all(k == str(p['number']) for v in data['components'].values()
                  for k, p in v['pinInfoMap'].items()), 'PIN_NUMBER')
        check(pins == want, 'SCH_PIN_NET')
        return dict(symbols=len(en), channels=len(en), pins=len(pins))

    def bill_check():
        require(bill)
        rows = xlsx(bill)
        check(rows, 'EMPTY_BOM')
        for field in ('Convert to PCB', 'Add into BOM'):
            report[field] = dict(missing=sum(field not in row for row in rows),
                                 blank=sum(row.get(field) == '' for row in rows),
                                 other=sum(row.get(field) not in (None, '', 'yes') for row in rows))
        for field in ('Convert to PCB', 'Add into BOM'):
            check(not any(report[field].values()), 'BOM_FLAGS ' + field)
        return bom(bill, board, refs)

    def linked():
        symbols = check_symbols(project, net)
        pcb = pcb_of(doc)
        en = parts(net)
        check(not delta(pcb, en), 'FIELD_DIFF')
        table = attrs(pcb)
        check(all(table[r][0]['attrs']['Channel ID'] == v['Channel ID'] for r, v in en.items()), 'CHANNEL_DIFF')
        result = compare(name, project, net, pin_map=want)
        report['pins'] = result
        check(result['netCheck'] == 'MATCH' and not result['diff'], 'PIN_DIFF')
        check(len(symbols) == len(refs), 'SYMBOL_COUNT')
        return dict(nativeChannels=len(en), symbols=len(symbols))

    ready = run('project', native)
    if ready:
        cache = []
        def decode():
            cache.append(docs(project))
            return 'OK'
        ready = run('decode', decode)
        if ready:
            doc = cache[0]
            run('board', lambda: geometry(doc, d, refs, filled=True))
            run('sheet', lambda: sheet(doc, d, refs))
    sch = run('source', source)
    run('bom', bill_check)
    if ready and sch:
        run('crossCheck', linked)
    else:
        report['crossCheck'] = 'NOT_RUN'
    if not issues:
        report['decision'] = MATCH
    return report


def batch(root, ret, selection):
    catalog = read(root / 'registry.json')['cases']
    check(set(catalog) == set(CASES) and len({c['projectHash'] for c in catalog.values()}) == 4, 'CATALOG')
    groups = {n: group(root, ret/n, n, catalog[n]) for n in selection}
    return dict(groups=groups, selection=list(selection), originalGate='BLOCKED',
                historicalMissing=['before.epro2', 'after.epro2', 'DRC captures'],
                nativeDRC='UNKNOWN', release=False)


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] not in CASES):
        sys.exit('Usage: current.py RETURN_DIR [BUS4|ADC4|BUS6|ADC6]')
    result = batch(Path(__file__).resolve().parents[2], Path(sys.argv[1]), sys.argv[2:] or CASES)
    print(json.dumps(result, indent=2))
    sys.exit(0 if all(g['decision'] == MATCH for g in result['groups'].values()) else 2)
