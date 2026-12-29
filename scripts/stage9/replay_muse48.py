"""Recheck the exact S48 pair. Read the return ZIP only as evidence."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

SENT = 'ea5296549838e316dee08309ebb113bde269dcff41a4828b17a8e3e84fcf334b'
RETURN = 'ef97457b5bab1298c6d84eaded8e52e8cde872a0173e3506513450e8ac849cdd'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, expected):
    data = Path(path).read_bytes()
    if sha(data) != expected:
        raise ValueError('Wrong S48 archive: ' + path)
    z = zipfile.ZipFile(io.BytesIO(data))
    assert z.testzip() is None
    return z


def offline(event, args):
    if event.startswith('socket.'):
        raise RuntimeError('Offline only')


def review(root, evidence):
    sys.path.insert(0, str(root / 'scripts/stage9'))
    from accept48 import FILE, load, rpc, strict
    cases = root / 'cases'
    archive, proof = load(cases)
    rows = (root / 'SHA256SUMS').read_text().splitlines()
    for row in rows:
        expected, name = row.split('  ', 1)
        assert sha((root / name).read_bytes()) == expected, name
    assert len(rows) == 93
    logs = evidence['workbench-log.txt'].decode('utf-8-sig').splitlines()
    tests = evidence['offline-test.txt'].decode('utf-8-sig').splitlines()
    for key in ('MATCH 93 files', 'S46 MATCH', 'S47 MATCH', 'S48 MATCH'):
        assert any(line.startswith(key) for line in tests)
    shots = {k for k in evidence if k.endswith('.png')}
    assert len({sha(evidence[k]) for k in shots}) == len(shots) == 19
    # The second browser session logs P2_* events without separate shot lines.
    second = {'shots/13-p2-reopened.png', 'shots/14-p2-record-match.png', 'shots/15-p2-altered-rejected.png'}
    assert shots == second | {'shots/'+s[5:]+'.png' for s in logs if s.startswith('shot ')}
    for line in ('REOPENED=true', 'RECEIPT_MATCH=true', 'BOARD_SECTION=true',
                 'AFTER35_EXPORT_VISIBLE=false HAS173=false', 'FEE35_RESULT_170count=2',
                 'FEE30_C165=true', 'NEG_RECALC_DISABLED=true', 'EMPTY_INCOMPLETE=true',
                 'P2_RECORD_MATCH=true 173=true'):
        assert line in logs, line
    assert any(s.startswith('P2_ALTERED:') and s.endswith('173=false') for s in logs)
    tpl = rpc(archive, 'template', proof)['template']
    prefix = next(s.split('=', 1)[1] for s in logs if s.startswith('TEMPLATE_JSON_HEAD='))
    assert 'TEMPLATE_KEYS='+','.join(tpl) in logs
    assert len(prefix) >= 300 and json.dumps(tpl, ensure_ascii=False, separators=(',', ':')).startswith(prefix)
    assert tpl['boards'] == 100 and tpl['mode'] == 'USER' and set(tpl['batches']) == set('ABC')
    name = 'S48_'+FILE+'_record.json'
    raw = evidence[name].decode('utf-8-sig')
    saved = strict(raw)
    matched = rpc(archive, 'replay', raw=raw)
    assert matched['status'] == 'MATCH'
    assert matched['packet'] == saved == rpc(archive, 'demo', proof)['packet']
    report = saved['report']
    assert report['source'] == 'DEMO' and report['unitScale'] == 10000
    assert report['boardQuote'] == 'INCOMPLETE' and report['verifiedSavings'] is None
    assert report['allowPurchase'] is False and report['release'] is False
    assert report['boards'] == 100 and report['currency'] == 'CNY'
    for version, total in zip('ABC', (157, 170, 173)):
        stage = report['stages'][version]
        assert stage['total'] == total*10000 == stage['components'] + sum(stage['fees'].values())
    delta = report['delta']
    assert [delta[k] for k in ('partsOnly', 'sourcing', 'net')] == [-50000, 30000, 160000]

    def calculate(quote):
        return rpc(archive, 'calculate', proof, raw=quote)

    def blocked(answer, why):
        assert answer['status'] == 'BLOCKED' and answer['reason'] == why and 'packet' not in answer

    def fixture(case):
        return (cases / (case+'.json')).read_text(encoding='utf-8-sig')

    assert calculate(fixture('demo'))['packet'] == saved
    for fee, total in ((350000, 170), (300000, 165), (-50000, None)):
        quote = deepcopy(saved['quote'])
        quote['batches']['C']['amounts']['assembly'] = fee
        answer = calculate(quote)
        if total is None:
            blocked(answer, 'AMOUNT')
        else:
            assert answer['packet']['report']['stages']['C']['total'] == total*10000
    for case, field, code in [('fee_missing', 'assembly', 'MISSING_FEE'),
                              ('short', 'C5160785', 'STOCK_SHORT')]:
        gap = calculate(fixture(case))['packet']['report']
        assert gap['scenario'] == 'INCOMPLETE' and gap['delta'] is None
        assert gap['stages']['C']['total'] is None and gap['stages']['C']['missing'][field] == code
    blocked(calculate(fixture('wrong_day')), 'MIXED_TERMS')
    blocked(rpc(archive, 'replay', raw=fixture('altered_record')), 'REPLAY_MISMATCH')
    return dict(sentSHA256=SENT, returnSHA256=RETURN, manifestFiles=len(rows),
                returnedSHA256={k: sha(v) for k, v in sorted(evidence.items())},
                screenshotCount=len(shots), templatePrefixChars=len(prefix),
                templateEvidence='keys and prefix only', projectSHA256=report['finalSHA256'],
                recordReplay='MATCH', alteredRecord='BLOCKED/REPLAY_MISMATCH',
                source='DEMO', boards=100, currency='CNY', totals=[157,170,173],
                assemblyToTotalC={'35':170,'30':165,'-5':'BLOCKED/AMOUNT'},
                missingAssembly='INCOMPLETE', shortC5160785='INCOMPLETE', wrongDay='BLOCKED/MIXED_TERMS',
                boardQuote='INCOMPLETE', verifiedSavings=None, allowPurchase=False, release=False)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 3:
        raise SystemExit('python -I -B replay_muse48.py CostPilot_S48_Muse.zip Muse_return_S48.zip')
    sys.addaudithook(offline)
    with pinned(sys.argv[1], SENT) as sent, pinned(sys.argv[2], RETURN) as received:
        with tempfile.TemporaryDirectory() as temp:
            sent.extractall(temp)
            files = {e.filename.split('/', 1)[1]: received.read(e) for e in received.infolist() if not e.is_dir()}
            print(json.dumps(review(Path(temp), files), indent=2))
