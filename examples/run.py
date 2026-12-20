"""Run any case by directory name, or all examples. Only local, trusted fixtures."""
from pathlib import Path
import hashlib, json, subprocess, sys, tempfile, zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def run(case):
    data = json.loads((case/'input.json').read_bytes())
    output = ROOT/'outputs'
    output.mkdir(exist_ok=True)
    check(not output.is_symlink(), 'Use a local outputs directory')
    dest = Path(tempfile.mkdtemp(dir=output, prefix=case.name+'-'))
    messages = data['messages']
    cmd = [sys.executable, '-X', 'utf8', '-B', str(ROOT/'brain/main.py'), 'ask',
           messages[0], '--action', data['action'], '--out', str(dest)]
    for msg in messages[1:]:
        cmd.extend(['--followup', msg])
    raw = subprocess.check_output(cmd, cwd=ROOT)
    result = json.loads(raw)
    check(result['provider']=='mock' and result['release'] is False, 'provider or release')
    rows = result['turns']
    statuses = [r['status'] for r in rows]
    check(statuses==data['expected'] and all(r['release'] is False for r in rows), statuses)
    if len(rows)>1:
        check(rows[0]['missing']==['mA'] and 'file' not in rows[0], 'missing current')
    r = rows[-1]
    files = list(dest.iterdir())
    if r['status']=='GENERATED':
        check(r['parameters']==data['parameters'], 'parameters')
        for key in data['parameters']:
            hits = r['evidence'][key]
            check(hits and all(1<=e['turn']<=len(messages) and e['quote'] and
                e['quote']==messages[e['turn']-1][e['start']:e['end']] for e in hits), key)
        check(len(files)==1 and files[0].name==r['file'] and files[0].suffix=='.epro2', 'project')
        board = files[0]
        check(hashlib.sha256(board.read_bytes()).hexdigest()==r['sha256'], 'digest')
        with zipfile.ZipFile(board) as z:
            check(z.testzip() is None and sorted(z.namelist())==sorted(['project2.json',board.stem+'.epru']), 'archive')
        check(r['nativeDRC']=='NOT_RUN' and r['requiresRepour'] is True, 'native status')
        check(all(r['counts'][k]==v for k,v in data['counts'].items()), 'readback counts')
    else:
        check(not files and 'file' not in r, 'unexpected output')
    if r['status']=='QUOTE_INCOMPLETE':
        scope = r['comparison']
        check(scope['classification']=='DESIGN_DIFFERENCES' and scope['optimizationEligible'] is False
              and scope['allowPurchase'] is False, 'comparison')
        check(len(r['rows'])==3 and all(x['totalCNY'] is None for x in r['rows']), 'missing prices')
    (dest/'result.json').write_bytes(raw)
    print(case.name, ' -> '.join(statuses), 'release=false', dest.relative_to(ROOT))

if __name__ == '__main__':
    cases = {p.parent.name:p.parent for p in sorted(HERE.glob('*/input.json'))}
    names = sys.argv[1:] or list(cases)
    check(len(cases)>=5 and all(n in cases for n in names), 'case names: '+', '.join(cases))
    for name in names:
        run(cases[name])
