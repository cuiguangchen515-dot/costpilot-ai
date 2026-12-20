"""Validate and pack only the two ADC6 exports. Does not open an EDA project."""
from pathlib import Path
import json
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'stage87r1'))
from current import check, sha, read, expected, unique, net_profile, fingerprint, parts, bom

FILES = ('schematic.enet', 'bom.xlsx')
BASE = Path(__file__).resolve().parents[2]


def inspect_pair(folder, spec):
    result = dict(case='ADC6', issues=[], files={}, status='BLOCKED', originalGate='BLOCKED',
                  release=False, nativeDRC='UNKNOWN', projectCrossCheck='NOT_RUN')
    refs = spec['bindings']
    board = spec['board']
    want = expected(board)
    for filename in FILES:
        p = folder/filename
        try:
            check(p.is_file() and not p.is_symlink(), 'MISSING_OR_LINK')
            check(0 < p.stat().st_size < 8_000_000, 'SIZE')
            digest = sha(p)
            result['files'][filename] = digest
            if filename == 'schematic.enet':
                data = read(p)
                state = net_profile(p)
                result['netProfile'] = state['profile']
                check(state['profile']=='SCH_FIELDS_PRESENT', 'NEED_SCH_PAGE')
                check(fingerprint(p)==spec['projectHash'], 'PROJECT_ID_MISMATCH')
                en = parts(p)
                check(set(en)==set(refs), 'DESIGNATORS')
                for r, binding in refs.items():
                    for key, value in binding.items():
                        check(en[r].get(key)==value, 'SOURCE_DRIFT '+r+' '+key)
                    check(en[r]['Convert to PCB']==en[r]['Add into BOM']=='yes', 'FLAGS '+r)
                check(set(data['designRule']['netRule']) == set(want.values()), 'NET_NAMES')
                rows = data['components']
                check(all(uid and uid==v['props']['Unique ID'] for uid,v in rows.items()), 'UID')
                nets = unique((v['props']['Designator']+'.'+k, q['net']) for v in rows.values()
                              for k,q in v['pinInfoMap'].items())
                check(all(str(q['number'])==k for v in rows.values() for k,q in v['pinInfoMap'].items()),
                      'PIN_NUMBER')
                check(nets==want, 'PIN_NET')
                result['source'] = dict(channels=len(en), symbols=len(en), pins=len(nets), nets=len(set(nets.values())))
            else:
                result['bom'] = bom(p,board,refs)
                check(digest not in spec['pastBills'], 'SAME_BYTES_AS_PRIOR_BOM_REVIEW_ORIGIN')
        except Exception as err:
            result['issues'].append(filename+' '+type(err).__name__+' '+str(err)[:120])
    if not result['issues']:
        result['status'] = 'PAIR_CONTENT_MATCH_PENDING_CROSS_CHECK'
    return result


def finish(base):
    folder = base/'ADC6'
    check(not folder.is_symlink() and folder.is_dir(), 'BAD_FOLDER')
    notes = folder/'01_review.txt'
    check(notes.is_file() and not notes.is_symlink() and notes.stat().st_size < 64000, 'NOTES')
    check(notes.read_bytes().strip() and sha(notes)!=sha(base/'01_review.txt'), 'FILL_REVIEW_FIRST')
    target = base/'Muse_return_S87_R2.zip'
    check(not target.exists(), 'DO_NOT_OVERWRITE')
    result = inspect_pair(folder,read(base/'spec.json'))
    log = json.dumps(result, indent=2)+'\n'
    payload = {'ADC6/01_review.txt': notes.read_bytes(), 'check.json': log.encode()}
    for name, digest in result['files'].items():
        f = folder/name
        check(not f.is_symlink() and sha(f)==digest, 'CHANGED_DURING_CHECK')
        payload['ADC6/'+name] = f.read_bytes()
    with zipfile.ZipFile(target,'x',8) as z:
        for key, data in payload.items():
            z.writestr('return87r2/'+key,data)
    with zipfile.ZipFile(target) as z:
        check(z.testzip() is None and len(z.namelist())==len(payload), 'CRC')
        for k,data in payload.items():
            check(z.read('return87r2/'+k)==data, 'CONTENT')
    print(log, target.name, len(payload), 'files', target.stat().st_size, 'bytes', sha(target))
    return 2 if result['issues'] else 0


if __name__=='__main__':
    if sys.argv[1:]==['--check']:
        report = inspect_pair(BASE/'ADC6',read(BASE/'spec.json'))
        print(json.dumps(report,indent=2))
        sys.exit(2 if report['issues'] else 0)
    if sys.argv[1:]:
        sys.exit('Usage: finish.py [--check]')
    sys.exit(finish(BASE))
