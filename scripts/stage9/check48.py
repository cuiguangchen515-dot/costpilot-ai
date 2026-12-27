"""Read a Muse S48 handoff against the distributed unmodified reference project."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from accept48 import FILE, load, rpc


def check(root, returned):
    archive, proof=load(root/'cases')
    expected=rpc(archive,'demo',proof)['packet']
    raw=(returned/('S48_'+FILE+'_record.json')).read_text(encoding='utf-8-sig')
    actual=rpc(archive,'replay',raw=raw)
    if actual['status']!='MATCH' or actual['packet']!=expected:
        raise ValueError('Please export the original 38 CNY DEMO case')
    print('MATCH S48 | original DEMO, 157/170/173, parts -5, full +3 | screenshots pending review | release=false')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:raise SystemExit('python -I -B scripts/stage9/check48.py RETURN_DIR')
    check(HERE.parents[1],Path(sys.argv[1]))
