"""Package the reviewed designs, including their original reference files, for private testing."""
import hashlib
import json
from pathlib import Path
import sys
from pack_c1 import ROOT, build
from accept24 import CASES, need


def pack(dest, frozen, native, bundle, review):
    index = ROOT/'evidence99/targets24.json'
    items = json.loads(index.read_bytes())
    files = {'samples24/targets.json': index, 'source/CostPilot_S24.bundle': bundle,
             'CostPilot_S24_Review.html': review}
    need(len(items) == len(CASES) and {r['case'].lower() for r in items} == set(CASES), 'INDEX')
    for item in items:
        key = item['case'].lower()
        origin = native/key.upper()/'after.epro2'
        need(hashlib.sha256(origin.read_bytes()).hexdigest() == item['input'], 'SOURCE_HASH')
        files['samples24/native/'+key+'.epro2'] = origin
        folder = frozen/key
        report = json.loads((folder/'report.json').read_bytes())
        need(report['origin']['sha256'] == item['input'] and report['after']['sha256'] == item['sha256']
             and key+'/'+report['after']['file'] == item['file'], 'IDENTITY')
        files[f'samples24/{key}/report.json'] = folder/'report.json'
        for version in ('before', 'after'):
            row = report[version]
            name = row['file']
            need(name == Path(name).name and name.endswith('.epro2'), 'PATH')
            need(hashlib.sha256((folder/name).read_bytes()).hexdigest() == row['sha256'], 'COPY_HASH')
            files[f'samples24/{key}/{name}'] = folder/name
    for name in ('parts14.json', 'receipt21.ts', 'lot18.ts', 'review24.ts'):
        files['frontend/src/studio/'+name] = ROOT/'frontend/src/studio'/name
    for name in ('test24.mjs', 'test_receipt21.mjs'):
        files['scripts/stage9/'+name] = ROOT/'scripts/stage9'/name
    build(dest, 'S22_S23_S24', files)


if __name__ == '__main__':
    pack(*map(Path, sys.argv[1:]))
