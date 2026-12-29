"""Run the intake component on Node 24 with a file read allowlist and a pipe-only backend."""
from pathlib import Path
import os,subprocess,sys,json,shutil
base=Path(__file__).resolve().parent
root=Path(sys.argv[1]).resolve()
repo=base.parents[1]
sys.path.insert(0,str(root/'brain'))
import intake
args=[shutil.which('node'),'--permission','--allow-fs-read='+str(repo),'--allow-fs-read='+str(root),
      '-r',str(base/'offline.cjs'),str(base/'ui.cjs'),str(root),'--pipe']
env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP','COMSPEC','LOCALAPPDATA')}
with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env) as proc:
    def local_only(event,args):
        if event.startswith(('socket.','subprocess.','os.system','os.startfile','os.spawn','os.exec','ctypes.dlopen')):
            raise RuntimeError('Offline only')
    sys.addaudithook(local_only)
    count=0
    for line in proc.stdout:
        if not line.startswith(b'RPC '):
            print(line.decode('utf8').strip())
            continue
        body=line[4:].strip()
        assert json.loads(body)['op']!='assist'
        data=intake.handle(body)
        proc.stdin.write(json.dumps(data).encode()+b'\n')
        proc.stdin.flush()
        count+=1
    assert proc.wait()==0 and count>=10,count
