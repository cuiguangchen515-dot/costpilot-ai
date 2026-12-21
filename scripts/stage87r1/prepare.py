"""Prepare a clean sibling directory. Do not reuse a prior run."""
import shutil
from pathlib import Path

if __name__ == '__main__':
    base = Path(__file__).resolve().parents[2]
    root = base.parent / 'return87r1'
    if (root.parent / 'Muse_return_S87_R1.zip').exists():
        raise SystemExit('Choose a clean parent directory')
    root.mkdir(exist_ok=False)
    for name in ('BUS4', 'ADC4', 'BUS6', 'ADC6'):
        (root / name).mkdir()
    shutil.copyfile(base / '01_review.txt', root / '01_review.txt')
    print('READY', root)
