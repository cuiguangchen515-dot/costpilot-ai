"""Read the five projects exported through the S75 browser checklist."""
from pathlib import Path
import base64
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'brain'))
import active60
import layout66
import mcu63


def verify(folder):
    original = None
    for name, module, variant in [('two',layout66,'2L'), ('inspected',layout66,'2L'),
                                   ('four',layout66,'4L'), ('led',mcu63,'LED'), ('gain3',active60,'G3')]:
        path = folder/(name+'.epro2')
        if not 0 < path.stat().st_size <= 375000:
            raise ValueError('SIZE')
        raw = path.read_bytes()
        if name == 'two':
            original = raw
        if name == 'inspected' and original != raw:
            raise ValueError('INSPECTION_CHANGED_ARCHIVE')
        item = module.recover(base64.b64encode(raw).decode(),100)
        assert item['variant'] == variant and item['release'] is False
        assert item['sha256'] == hashlib.sha256(raw).hexdigest()
        print('MATCH',name,variant,item['sha256'])
    print('S75 EXPORTS MATCH | 5 projects | inspection preserved bytes | release=false')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit('Use Python without -O: check75.py exports')
    verify(Path(sys.argv[1]))
