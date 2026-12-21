"""Validate a desktop return archive without extracting it. Does not authenticate the sender."""
import argparse
import hashlib
import zipfile
from datetime import datetime
from native99 import parse, need, REFS, Stop


def review(path):
    with zipfile.ZipFile(path) as z:
        need(sorted(z.namelist()) == ['SHA256SUMS.txt','report.json'], 'MEMBERS')
        need(all(0 < i.file_size < 50000 for i in z.infolist()), 'SIZE')
        raw = z.read('report.json')
        need(z.read('SHA256SUMS.txt') == (hashlib.sha256(raw).hexdigest()+'  report.json\n').encode(), 'HASH')
    d = parse(raw.decode('utf8'))
    need(d['version']=='S9.9' and d['release'] is False, 'VERSION')
    need(datetime.fromisoformat(d['utc']).tzinfo is not None, 'TIME')
    if d['status']=='BLOCKED':
        return 'BLOCKED'
    need(d['status']==d['live']=='LIVE_FIELDS_MATCH' and d['stage']=='DONE' and d['case']=='BUS6', 'LIVE')
    need(d['referenceSha256']==REFS['BUS6'] and d['folder']=='NOT_RUN', 'REFERENCE')
    need(d['liveDiff']=={} and 'reason' not in d, 'DIFF')
    need(d['expected']==dict(parts=12,pads=49,nets=9,tracks=107,vias=38)
         and all(type(v) is int for v in d['expected'].values()), 'COUNTS')
    if d['nativeDRC']=='NOT_RUN':
        need('drcGroups' not in d, 'GROUPS')
        return 'LIVE_REPORT_CONSISTENT_DRC_NOT_RUN'
    need(d['nativeDRC']=='PASS' and type(d['drcGroups']) is int and d['drcGroups']==0, 'DRC')
    return 'LIVE_AND_DRC_REPORT_CONSISTENT'


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('report')
    try:
        state=review(ap.parse_args().report)
    except Exception as e:
        state='INVALID_'+(str(e) if isinstance(e,Stop) else type(e).__name__)
    print(state,'release=false')
    raise SystemExit(0 if state.startswith('LIVE_') else 2)
