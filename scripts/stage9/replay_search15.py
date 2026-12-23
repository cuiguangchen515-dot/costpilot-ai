"""Verify the fixed S15.1 kit and the exact set of manually reviewed UI images."""
import hashlib
import json
import struct
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
KIT = '12caf30416ca35b223f4555f2c16444308cfa044d2810caaf20313f1b80326ea'
RETURN = '63593703aa993a6be4810bb9f9e35fa6c081c2cd9fb2cca28c0e45554dea0f6b'
BASE = 'CostPilot_S15_1/'
# Observations transcribed from the six images. No OCR or browser is run here.
CASES = [
    ('01-all-unchecked', '', False, 34),
    ('02-search-未绑定', '未绑定', False, 20),
    ('03-search-待绑定', '待绑定', False, 20),
    ('04-待绑定-checked', '待绑定', True, 0),
    ('05a-search-C2170129', 'C2170129', False, 2),
    ('05b-search-MCP3008', 'MCP3008', False, 1),
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(kit_path, return_path):
    require(digest(kit_path.read_bytes()) == KIT and digest(return_path.read_bytes()) == RETURN,
            'ARCHIVE_PAIR')
    with ZipFile(kit_path) as kit, ZipFile(return_path) as result:
        require(kit.testzip() is None and result.testzip() is None, 'CRC')
        manifest = kit.read(BASE+'SHA256SUMS.txt').decode().splitlines()
        require(len(manifest) == 309, 'MANIFEST')
        for line in manifest:
            expected, name = line.split('  ', 1)
            require(digest(kit.read(BASE+name)) == expected, name)
        catalog = 'frontend/src/studio/parts14.json'
        parts = json.loads(kit.read(BASE+catalog))
        require(parts == json.loads((ROOT/catalog).read_bytes()), 'CATALOG')
        js = digest(kit.read(BASE+'web/studio.js'))
        shots = {}
        for entry in result.infolist():
            if entry.filename.endswith('.png'):
                name = entry.filename
                if not entry.flag_bits & 0x800:
                    name = name.encode('cp437').decode('utf8')
                shots[name] = result.read(entry)
        require(len(shots) == len(CASES), 'SCREENSHOTS')
        rows = []
        for stem, term, only, seen in CASES:
            path = 'shots/'+stem+'.png'
            raw = shots[path]
            require(raw[:8] == b'\x89PNG\r\n\x1a\n' and
                    struct.unpack('>II', raw[16:24]) == (1366, 1000), path)
            if term in ('未绑定', '待绑定'):
                matches = [p for p in parts if p['code'] == 'UNBOUND']
            elif term == 'C2170129':
                matches = [p for p in parts if p['code'] == term]
            else:
                matches = [p for p in parts if term in p['model']]
            expected = sum(not only or p['code'] != 'UNBOUND' for p in matches)
            require(expected == seen, 'COUNT '+path)
            rows.append(dict(image=path, sha256=digest(raw), query=term, onlyRecorded=only,
                             manuallyObserved=seen, catalogCount=expected))
    return dict(date='2026-12-23', patch='ef2f5d9', kitSHA256=KIT, returnSHA256=RETURN,
                studioJS=js, reviewedScreens=rows, source='Muse Chromium screenshots',
                result='PASS', scope='S13_S15_SOFTWARE', realQuote='INCOMPLETE',
                verifiedSavingsCNY=None, airwires='UNKNOWN', release=False)


if __name__ == '__main__':
    actual = audit(*map(Path, sys.argv[1:]))
    require(actual == json.loads((ROOT/'evidence99/search15.json').read_bytes()), 'RECEIPT')
    print('MATCH 309 kit files / 6 manually reviewed screen hashes and catalog counts / release=false')
