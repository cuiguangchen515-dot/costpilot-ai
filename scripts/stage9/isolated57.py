"""Run one acceptance group with python -I -S -B. No site hooks, socket calls or subprocesses."""
import sys
import runpy
from pathlib import Path


def offline(event,args):
    if event.startswith(('socket.', 'subprocess.', 'os.spawn', 'os.exec', 'os.system',
                         'os.startfile', 'ctypes.dlopen')):
        raise RuntimeError('isolated mode: '+event)


if __name__=='__main__':
    if (not __debug__ or not sys.flags.no_site or not sys.flags.isolated or
            len(sys.argv)!=2 or sys.argv[1] not in ('48','51','54','57')):
        raise SystemExit('python -I -S -B scripts/stage9/isolated57.py 48|51|54|57')
    script=Path(__file__).resolve().with_name('accept'+sys.argv.pop()+'.py')
    sys.addaudithook(offline)
    runpy.run_path(str(script),run_name='__main__')
