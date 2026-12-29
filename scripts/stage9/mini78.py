"""Offline CP78 verification and loopback workbench."""
import sys,hashlib,os,runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parent
if not __debug__ or sys.version_info<(3,11):raise SystemExit('Python 3.11+ without -O required')
os.environ.pop('DEEPSEEK_API_KEY',None)
os.environ['COSTPILOT_ALLOW_LIVE']='0'
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'brain'))
lines=(ROOT/'SHA256SUMS').read_text('utf8').splitlines()
for line in lines:
    pin,k=line.split('  ',1)
    path=(ROOT/k).resolve()
    if not path.is_relative_to(ROOT) or hashlib.sha256(path.read_bytes()).hexdigest()!=pin:
        raise SystemExit('Mismatch: '+k)
print('MATCH',len(lines),'files | release=false',flush=True)
args=sys.argv[1:] or ['test']
if args==['verify']:raise SystemExit()
if args in (['test'],['legacy']):
    def offline(event,args):
        if event.startswith(('socket.','subprocess.','os.system','os.startfile','ctypes.dlopen')):
            raise RuntimeError('offline only')
    sys.addaudithook(offline)
    sys.argv=sys.argv[:1]
    if args==['test']:
        runpy.run_path(str(ROOT/'scripts/stage9/accept78.py'),run_name='__main__')
        raise SystemExit()
    runpy.run_path(str(ROOT/'scripts/stage9/response75.py'),run_name='__main__')
    runpy.run_path(str(ROOT/'scripts/stage9/accept66.py'),run_name='__main__')
    runpy.run_path(str(ROOT/'scripts/stage9/accept69.py'),run_name='__main__')
    runpy.run_path(str(ROOT/'scripts/stage9/accept72.py'),run_name='__main__')
    runpy.run_path(str(ROOT/'scripts/stage9/accept75.py'),run_name='__main__')
elif args[0]=='serve' and len(args)<=2:
    from serve_studio import Handler,ThreadingHTTPServer,enabled
    assert not enabled()
    port=int(args[1]) if len(args)==2 else 8778
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        print('CostPilot S78 http://127.0.0.1:%d/ | offline | release=false'%server.server_port,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
else:raise SystemExit('verify / test / legacy / serve [port]')
