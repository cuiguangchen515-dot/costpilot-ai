"""Replay the reviewed RC input locally. No network, model access or repricing of real parts."""
from pathlib import Path
from zipfile import ZipFile
import sys,hashlib,json
from unittest.mock import patch
def deny(event,args):
 if event.startswith(('socket.','subprocess.','os.spawn','os.exec','os.system','os.startfile')):
  raise PermissionError('offline only')
sys.addaudithook(deny)
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
import editor,reprice
def need(cond,msg):
 if not cond: raise ValueError(msg)
p=Path(sys.argv[1])
need(hashlib.sha256(p.read_bytes()).hexdigest()=='de1c6972a48cf5cba2fe6fde4da37008a39c8ffe83c93c6195c819d8f3d4aeb0','return')
with ZipFile(p) as z:
 read=lambda k:z.read('combined_f4fe9499/'+k)
 flow=json.loads(read('RC_flow.json'))
 original,changed=map(read,[flow['original'],flow['edited']])
e=editor.Editor('RC',flow['original'],original)
def run(op,**args):
 out=e.run(dict(op=op,version=e.version,**args))
 need(out['release'] is False,'release')
 out.pop('archive',None)
 return out
base=run('inspect')
nonce=Path(flow['edited']).stem.split('_')[-1]
with patch.object(editor.secrets,'token_hex',side_effect=lambda n:nonce if n==6 else 'offline-test-only'):
 pre=run('preview',text=flow['command'])
need(pre['status']=='PREVIEW' and len(pre['plan']['steps'])==2,'preview')
applied=run('apply',ticket=pre['ticket'])
import io
need(applied['status']=='APPLIED' and applied['sha256']==pre['plan']['target'],'preview_apply')
need(hashlib.sha256(changed).hexdigest()==flow['plan']['target'],'receipt')
with ZipFile(io.BytesIO(e.stack[-1].data)) as a, ZipFile(io.BytesIO(changed)) as b:
 need(a.namelist()==b.namelist() and len(set(a.namelist()))==len(a.namelist())==2 and all(a.read(n)==b.read(n) for n in a.namelist()),'changed_content')
 def platform_offsets(data,z):
  # Verify the central directory and isolate only "version made by" OS bytes.
  pos=z.start_dir
  offsets=[]
  for item in z.infolist():
   need(data[pos:pos+4]==b'PK\x01\x02' and data[pos+5]==item.create_system,'central')
   offsets.append(pos+5)
   pos+=46+sum(int.from_bytes(data[pos+j:pos+j+2],'little') for j in (28,30,32))
  return offsets
 local=e.stack[-1].data
 different=[i for i,(x,y) in enumerate(zip(local,changed)) if x!=y]
 platform=bool(len(local)==len(changed) and different==platform_offsets(local,a)==platform_offsets(changed,b)
               and all({local[i],changed[i]}=={0,3} for i in different))
 print('ZIP', 'IDENTICAL' if local==changed else 'OS_METADATA_ONLY' if platform else 'CONTENT_MATCH_ONLY')
 print('archives',applied['sha256'],flow['plan']['target'])
meta=reprice.changes(e)
need(len(meta['changes'])==2,'changes')
undo=run('undo')
need(undo['sha256']==base['sha256'] and e.stack[-1].data==original and reprice.changes(e)['changes']==[],'restore')
bad=run('preview',text='把 R1 改为 68 kΩ，同时把 C1 换成 10')
need(bad['status']=='NEEDS_INPUT' and e.pending is None and e.stack[-1].data==original,'missing unit')
meta.update(targetHz=1060,offsetPercent=round((meta['currentMetric']['value']/1060-1)*100,2))
quote=dict(editQuote=meta,count=3,demo=True,rows=flow['afterDemo'],priceSource='Muse 回传的模拟报价',priceAsOf='UNKNOWN')
if len(sys.argv)==3:
 with Path(sys.argv[2]).open('xb') as out:
  out.write(json.dumps(dict(states=[base,applied,undo],quote=quote,blocked=bad)).encode())
print('RC',base['sha256'][:12],applied['sha256'][:12],undo['sha256'][:12],bad['status'],meta['offsetPercent'])
