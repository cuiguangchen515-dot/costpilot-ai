"""Offline distribution entry. Run with Python 3.11+."""
from pathlib import Path
import sys,hashlib,runpy,os
ROOT=Path(__file__).resolve().parents[2] if Path(__file__).name=='mini45.py' else Path(__file__).resolve().parent
def verify():
    lines=(ROOT/'SHA256SUMS').read_text('utf8').splitlines()
    for row in lines:
        sha,name=row.split('  ',1)
        p=(ROOT/name).resolve()
        if not p.is_relative_to(ROOT) or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:
            raise SystemExit('MISMATCH '+name)
    print('MATCH',len(lines),'files | release=false',flush=True)

if __name__=='__main__':
    if not __debug__ or sys.version_info<(3,11):raise SystemExit('Use Python 3.11+ without -O')
    mode=sys.argv[1:] or ['test']
    if mode not in [['verify'],['test'],['matrix'],['geometry'],['serve']]:raise SystemExit('verify / test / matrix / geometry / serve')
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(ROOT/'brain'))
    if (ROOT/'SHA256SUMS').exists() or Path(__file__).name=='run.py':verify()
    os.environ['COSTPILOT_ALLOW_LIVE']='0'
    os.environ.pop('DEEPSEEK_API_KEY',None)
    if mode==['serve']:
        sys.argv=sys.argv[:1]
        runpy.run_path(str(ROOT/'brain/serve_studio.py'),run_name='__main__')
    elif mode!=['verify']:
        def offline(event,args):
            if event.startswith('socket.'):raise RuntimeError('offline verification')
        sys.addaudithook(offline)
        sys.argv=sys.argv[:1]+(['--'+mode[0]] if mode in (['matrix'],['geometry']) else [])
        if mode==['test']:
            runpy.run_path(str(ROOT/'scripts/stage9/accept42.py'),run_name='__main__')
        script='accept45.py' if mode==['test'] else 'accept33.py'
        runpy.run_path(str(ROOT/'scripts/stage9'/script),run_name='__main__')
