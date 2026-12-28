"""Recompute a Parts69 export from the exact project and, if needed, original CSV."""
from pathlib import Path
import base64
import csv
import io
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
from providers import strict
from studio import handle_reopen


def verify(project, report, bom, source=None):
    raw = project.read_bytes()
    data = strict(report.read_text('utf-8-sig'))
    family = data['report']['file'].split('_')[0]
    args = dict(family=family, op='parts69', archive=base64.b64encode(raw).decode(),
                boards=data['report']['boards'], csv=source.read_bytes().decode('utf-8-sig') if source else None)
    response = handle_reopen(json.dumps(args).encode())
    if response['status'] != 'QUOTED':raise ValueError(response['reason'])
    d = response['report']
    selected = next((o for o in d['options'] if o['id']==data['selected']), None)
    canonical = lambda a:json.dumps(a, sort_keys=True, allow_nan=False)
    if not selected or canonical(data)!=canonical(dict(report=d, selected=selected['id'])):
        raise ValueError('REPORT_DRIFT')
    table = list(csv.reader(io.StringIO(bom.read_text('utf-8-sig')),strict=True))
    expected = ['ref,original,code,model,brand,boards,projectSHA256,review'.split(',')]
    for v in selected['rows']:
        k=v['supplier']
        expected.append([v['ref'],v['original'],k,v['model'],d['parts'][k]['label'],str(d['boards']),
                         d['sha256'],'KEEP' if v['original']==k else 'REVIEW_REQUIRED'])
    if expected!=table:raise ValueError('BOM_DRIFT')
    print('MATCH', d['file'], d['sha256'][:12], d['boards'], d['book']['mode'], selected['id'],
          'amount10000=',selected['amount'], 'release=false')
    return d


if __name__=='__main__':
    if len(sys.argv) not in (4,5):
        raise SystemExit('check69.py board.epro2 report.json review.csv [quotes.csv]')
    verify(*map(Path,sys.argv[1:]))
