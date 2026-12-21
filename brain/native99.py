"""S9.9: deterministic native PCB audit for frozen CP98 samples. Never writes EDA."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys
import zipfile

from folder98 import Stop, need, single, docs, rows, signature, read, parse
from folder99 import scan99
from desktop98 import discover
from via99 import via_report

ROOT = Path(__file__).resolve().parent.parent
REFS = {
    'BUS6':'4710844a9d6122f686cc7162ffbe7563c3a3b4d1ec119ca2a69abbc29082d601',
    'BUS4':'b42171ea0f4e7f38ab552ac475e7b83394b7409a546231d21f9fe792efffa21a',
    'RC':'f023ef43bd279671b56a1c444896af14cbb855dd70d33ab85e8b004dc16de58e',
}


def reference(case):
    path = ROOT / 'refs99' / ('CP98_' + case + '.epro2')
    need(hashlib.sha256(read(path)).hexdigest() == REFS[case], 'REFERENCE_HASH')
    with zipfile.ZipFile(path) as z:
        blob = z.read(single(n for n in z.namelist() if n.endswith('.epru')))
    return single(v for (k, _), v in docs(blob).items() if k == 'PCB')


def project(page):
    s = signature(page)
    return dict(parts=[[r, *a[5:]] for r, a in s['parts'].items()],
                pads=[[r, n, v] for (r, n), v in s['pads'].items()],
                nets=list(s['nets']),
                tracks=[[v[k] for k in ('netName','layerId','startX','startY','endX','endY','width')]
                        for _, v in rows(page,'LINE')],
                vias=[[v[k] for k in ('netName','centerX','centerY','holeDiameter','viaDiameter')]
                      for _, v in rows(page,'VIA')])


def fields(obj):
    # Ordered positional rows. Use Counter so duplicates cannot silently vanish.
    need(type(obj) is dict and set(obj) == {'parts','pads','nets','tracks','vias'}, 'FIELDS')
    need(all(type(a) is list and len(a) < 50000 for a in obj.values()), 'FIELD_LIST')

    def name(x):
        need(type(x) is str and x.strip(), 'EMPTY_NAME')
        return x

    def number(x):
        need(type(x) in (int,float) and math.isfinite(x) and abs(x) < 1e8, 'NUMBER')
        return round(x, 5)

    def layer(x):
        need(type(x) is int and 1 <= x <= 255, 'LAYER')
        return x

    nets = Counter(map(name, obj['nets']))
    need(nets and max(nets.values()) == 1, 'NETS')
    parts, pads = {}, {}
    tracks, vias = Counter(), Counter()
    for r, l, x, y, angle in obj['parts']:
        need(name(r) not in parts, 'DUPLICATE_PART')
        parts[r] = (layer(l), number(x), number(y), number(angle) % 360)
    for r, n, net in obj['pads']:
        key = (name(r), name(n))
        need(r in parts and key not in pads and name(net) in nets, 'PAD_MAP')
        pads[key] = net
    need(parts and set(parts) == {k[0] for k in pads}, 'PAD_COVERAGE')
    for net, l, x, y, u, v, width in obj['tracks']:
        a, b = sorted(((number(x),number(y)), (number(u),number(v))))
        need(name(net) in nets and number(width) > 0 and a != b, 'TRACK')
        tracks[net,layer(l),a,b,number(width)] += 1
    for net, x, y, hole, outer in obj['vias']:
        need(name(net) in nets and 0 < number(hole) < number(outer), 'VIA')
        vias[net,number(x),number(y),number(hole),number(outer)] += 1
    return dict(parts=Counter(parts.items()), pads=Counter(pads.items()), nets=nets,
                tracks=tracks, vias=vias)


def delta(expected, actual):
    return {k:dict(missing=sum((v-actual[k]).values()), extra=sum((actual[k]-v).values()))
            for k,v in expected.items() if v != actual[k]}


def check_folder(data, page):
    need(data['state'] == 'FOLDER_READ', 'NO_PCB')
    diff = delta(fields(project(page)), fields(project(data['pcb'])))
    a, b = signature(page), data['signature']
    for k in ('outline', 'zones', 'stack'):
        if a[k] != b[k]:
            diff[k] = 'DIFF'
    if {k:v[:5] for k,v in a['parts'].items()} != {k:v[:5] for k,v in b['parts'].items()}:
        diff['bindings'] = 'DIFF'
    return diff


def cli(exe, args):
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(('OPENAI_', 'DEEPSEEK_', 'COSTPILOT_'))}
    p = subprocess.run([exe,*args], shell=False, stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=105, env=env)
    need(p.returncode == 0 and 0 < len(p.stdout) <= 2_000_000, 'CLI_EXIT')
    result = parse(p.stdout.decode('utf-8-sig'))
    need(result.get('ok') is True, 'CLI_ERROR')
    value = result['value']
    need(type(value) is (list if args[0] == 'session' else dict), 'CLI_SHAPE')
    return value


def session(sessions, name, index):
    def matches(s):
        if s.get('status') != 'alive' or s.get('headless') is not False:
            return False
        path = s.get('path')
        if index:
            return bool(path and Path(path).absolute() == Path(index).absolute())
        if path:
            return PureWindowsPath(path).name == name + '.eprj3'
        return re.search(r'(?<![\w.-])' + re.escape(name) + r'(?![\w.-])', s.get('title') or '')
    found = [s['sessionId'] for s in sessions if matches(s)]
    need(len(found) == 1 and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,159}', found[0]), 'SESSION_NOT_UNIQUE')
    return found[0]


def audit(case=None, index=None, pcb=None, exe=None, drc=False, request=cli):
    r = dict(version='S9.9', release=False, status='BLOCKED', folder='NOT_RUN',
             live='NOT_RUN', nativeDRC='NOT_RUN', stage='INPUT')
    try:
        need((case in REFS or case is None) and (index or (case and exe)), 'INPUT')
        need(not pcb or index, 'INDEX_REQUIRED')
        need(not exe or case, 'CASE_REQUIRED')
        need(not drc or exe, 'LIVE_REQUIRED')
        data = None
        if case:
            r.update(stage='REFERENCE', case=case, referenceSha256=REFS[case])
            page = reference(case)
            expected = fields(project(page))
            r['expected'] = {k:sum(v.values()) for k,v in expected.items()}
        if index:
            r['stage'] = 'FOLDER'
            data = scan99(index, pcb)
            r.update(folder=data['state'], counts=data['report'])
            if case:
                r['folderDiff'] = check_folder(data, page)
                need(not r['folderDiff'], 'FOLDER_DIFF')
                r['folder'] = 'FOLDER_FIELDS_MATCH'
        if exe:
            r['stage'] = 'DOCTOR'
            binary = discover(exe)
            conn = request(binary, ['doctor'])
            need(conn.get('connected') is True and conn.get('versionMatch') is True, 'CONNECTION_OR_VERSION')
            name = 'CP98_' + case
            r['stage'] = 'SESSION'
            key = session(request(binary,['session','list']), name, index)
            js = Path(__file__).with_suffix('.js')
            need(hashlib.sha256(read(js).replace(b'\r\n',b'\n')).hexdigest() ==
                 'a9059671214a87db2602f44bb0337890f62b69b1899454fe3ebc8fabe86a204e', 'SCRIPT_CHANGED')
            def invoke(run_drc):
                args = dict(name=name, uid=data['uid'] if data else None, drc=run_drc)
                v = request(binary,['invoke','--session',key,'--code-file',str(js),'--args',
                                   json.dumps(args,separators=(',',':')),'--timeout','90000'])
                if v.get('state') != 'READ':
                    if v.get('step') in ('FOCUS','PARTS','PADS','LINES','VIAS','NETS','DETAILS','DRC','DOCUMENT'):
                        r['apiStep'] = v['step']
                    raise Stop(v['state'] if v.get('state') in (
                        'PAD_OWNER','FOCUS_CHANGED','WRONG_DOCUMENT','DRC_SHAPE','API_ERROR') else 'LIVE_REPLY')
                actual = fields(v['before'])
                r['liveDiff'] = delta(expected, actual)
                r['observed'] = {k:sum(v.values()) for k,v in actual.items()}
                r['matchedFields'] = sorted(set(expected)-set(r['liveDiff']))
                if case == 'BUS6':
                    r['diagnostic'] = 'S9.9-R1'
                    r['viaAudit'] = via_report(expected['vias'], actual['vias'], v['before']['vias'])
                need(not r['liveDiff'], 'LIVE_DIFF')
                return v
            r['stage'] = 'LIVE'
            invoke(False)
            r['live'] = 'LIVE_FIELDS_MATCH'
            if drc:
                r.update(stage='DRC', nativeDRC='UNCONFIRMED')
                v = invoke(True)
                need(not delta(expected, fields(v['after'])), 'CHANGED_DURING_DRC')
                passed, groups = v['drc']['passed'], v['drc']['groups']
                need(type(passed) is bool and type(groups) is int and groups >= 0, 'DRC_SHAPE')
                r['drcGroups'] = groups
                r['nativeDRC'] = 'PASS' if passed and groups == 0 else ('FAIL' if not passed else 'CONFLICT')
                need(r['nativeDRC'] == 'PASS', 'DRC_NOT_CLEAN')
        if index:
            r['stage'] = 'RECHECK'
            need(scan99(index, pcb)['digest'] == data['digest'], 'SNAPSHOT_CHANGED')
        r.update(stage='DONE',status=r['live'] if exe else r['folder'])
    except Stop as e:
        r['reason'] = str(e)
    except subprocess.TimeoutExpired:
        r['reason'] = 'TIMEOUT'
    except Exception as e:
        r['reason'] = type(e).__name__
    return r


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--case', choices=REFS)
    ap.add_argument('--index', type=Path)
    ap.add_argument('--pcb', help='Exact .epcb2 filename, required with multiple boards')
    ap.add_argument('--exe', help='Official executable of an already running editor')
    ap.add_argument('--drc', action='store_true')
    result = audit(**vars(ap.parse_args()))
    print(json.dumps(result, sort_keys=True))
    sys.exit(0 if result['status'] in ('FOLDER_READ','FOLDER_FIELDS_MATCH','LIVE_FIELDS_MATCH') else 2)
