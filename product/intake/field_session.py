"""Private localhost exercise with synthetic inputs. No external I/O, no payload logging."""
from pathlib import Path
import sys,os,json,hashlib,secrets,threading,base64,re,datetime
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import native_receipt as nr

def spec_set(seed):
    # A held-out two-channel monitor input. No module template or prebuilt board.
    nr.need(type(seed)==int and 0<=seed<2**32,'Invalid sample seed')
    w,h=44+seed%5,26+seed//5%4
    row=10+seed//20%4
    val=('1k','2.2k','4.7k')[seed//80%3]
    text=f"""ref,value,package,pins,x,y,angle
J4,SENSOR_PAIR,HDR3,RAW_A GND RAW_B,4,{row},90
R21,{val},0603,RAW_A CH_A,,,
C21,100n,0603,CH_A GND,,,
R22,3.3k,0603,RAW_B CH_B,,,
C22,47n,0603,CH_B GND,,,
J5,ADC_PAIR,HDR3,CH_A GND CH_B,{w-4},{row},90"""
    a=dict(width=w,height=h,qty=23+seed//240%214,csv=text)
    b=dict(a,csv=text.replace('R22,3.3k,','R22,6.8k,'))
    return dict(A=a,B=b,Open=dict(b,csv=b['csv'].replace('CH_B GND,,,','LOST GND,,,')),
                Lock=dict(b,csv=b['csv'].replace(f',{w-4},{row},90',f',4,{row},90')))
def jsonbytes(v):return json.dumps(v,ensure_ascii=False,indent=2).encode()
def write_new(p,data):
    with p.open('xb') as f:f.write(data)
def checkfolder(d):
    nr.need(d.is_dir() and not d.is_symlink() and not d.resolve().is_relative_to(HERE),'选择包外独立目录')
def seedof(d):
    f=d/'trial.json'
    nr.need(f.is_file() and not f.is_symlink() and f.stat().st_size<500,'缺少 trial.json')
    row=json.loads(f.read_bytes())
    nr.need(row==dict(seed=row['seed'],manifest=nr.sha((HERE/'SHA256SUMS.txt').read_bytes())),'试题与当前版本不一致')
    return row['seed']
def prepare(d):
    checkfolder(d)
    if not (d/'trial.json').exists():
        write_new(d/'trial.json',jsonbytes(dict(seed=secrets.randbits(32),manifest=nr.sha((HERE/'SHA256SUMS.txt').read_bytes()))))
    samples=spec_set(seedof(d))
    for name,spec in samples.items():
        f=d/(name+'.json')
        if not f.exists():write_new(f,jsonbytes(spec))
        nr.need(not f.is_symlink() and f.read_bytes()==jsonbytes(spec),'请勿改写测试输入 '+name)
    if not (d/'field.json').exists():write_new(d/'field.json',(HERE/'field.template.json').read_bytes())
    for key in ('V33','Nine'):
        folder=d/key
        folder.mkdir(exist_ok=True)
        nr.need(not folder.is_symlink() and folder.resolve().parent==d.resolve(),'非法证据目录')
        project=nr.load('Cases/'+key+'.result.json')['board']['filename'][:-6]
        record=dict(project=project,editor=None,observedAt=None,erc=[None]*4,first=[None,None],
                    second=[None,None],airwires=None,saved=None,bothTabsClosed=None,reopenedSame=None)
        if not (folder/'counts.json').exists():write_new(folder/'counts.json',jsonbytes(record))
    return samples
def event(q,r,samples):
    if not isinstance(q,dict) or q.get('op')!='custom':return
    case=next((k for k,s in samples.items() if q.get('spec')==s),None)
    action=q.get('action')
    if not case or action not in ('build','verify','stock'):return
    tag='OTHER'
    if r.get('release') is False:
        if r.get('status')=='OK':
            b=r.get('board',{})
            if action=='build' and b.get('unconnected')==0 and b.get('release') is False and b.get('approvedForFabrication') is False and r.get('nativeFile') and r.get('archive'):
                tag='BUILT'
            if action=='verify' and r.get('checked'):tag='VERIFIED'
            if action=='stock' and r.get('form'):tag='DRAFT'
        if r.get('status')=='BLOCKED' and not set(r).intersection(('archive','nativeFile','board','checked','comparison','native')):
            s=r.get('reason','')
            if '单端网络' in s:tag='OPEN_BLOCKED'
            if '器件间距' in s:tag='LOCK_BLOCKED'
            if '原包不一致' in s:tag='STALE_BLOCKED'
    artifact=None
    if action=='build' and tag=='BUILT':artifact=r['sha256']
    if action=='verify' and q.get('verify'):artifact=nr.sha(base64.b64decode(q['verify'],validate=True))
    return dict(case=case,action=action,outcome=tag,archive=artifact)

def evaluate(rows):
    expected=[('A','build','BUILT'),('A','verify','VERIFIED'),('B','build','BUILT'),('B','verify','STALE_BLOCKED'),
              ('B','verify','VERIFIED'),('Open','build','OPEN_BLOCKED'),('Lock','build','LOCK_BLOCKED')]
    pos=0;ids={};invalid=False
    for e in rows:
        nr.need(set(e)=={'case','action','outcome','archive','time'} and e['case'] in ('A','B','Open','Lock')
            and e['action'] in ('build','verify','stock') and e['outcome'] in ('BUILT','VERIFIED','STALE_BLOCKED','OPEN_BLOCKED','LOCK_BLOCKED','DRAFT','OTHER')
            and (e['archive'] is None or re.fullmatch('[a-f0-9]{64}',e['archive'])) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00',e['time']),'接口记录字段不符')
        key=e['case'],e['action'],e['outcome']
        if e['case'] in ('Open','Lock') and e['action']=='build' and e['outcome']!=('OPEN_BLOCKED' if e['case']=='Open' else 'LOCK_BLOCKED'):invalid=True
        if e['action']=='verify' and e['case']=='B' and ids.get('A') and e['archive']==ids['A'] and e['outcome']!='STALE_BLOCKED':invalid=True
        if pos==len(expected) or key!=expected[pos]:continue
        if pos in (0,2):
            if not e['archive'] or e['archive'] in ids.values():continue
            ids[e['case']]=e['archive']
        if pos in (1,3,4) and e['archive']!=ids['B' if pos==4 else 'A']:continue
        pos+=1
    return dict(status='BLOCKED' if invalid else 'PENDING_HUMAN' if pos==len(expected) else 'INCOMPLETE',
                steps=pos,required=len(expected),next=expected[pos] if pos<len(expected) else None)
def serve(d):
    samples=prepare(d)
    os.environ['COSTPILOT_ALLOW_LIVE']='0'
    os.environ.pop('DEEPSEEK_API_KEY',None)
    base=HERE/'CostPilot'
    sys.path[:0]=[str(base),str(base/'brain')]
    import start
    start.verify()
    import intake,serve_studio,studio
    nr.need(not studio.enabled() and not intake.AI_ENABLED,'要求离线工作台')
    original=intake.handle
    lock=threading.Lock()
    dest=d/'events.jsonl'
    nr.need(not dest.is_symlink() and (not dest.exists() or dest.stat().st_nlink==1),'非法日志位置')
    def trace(raw):
        result=original(raw)
        try:
            row=event(json.loads(raw),result,samples)
            if row:
                row['time']=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
                with lock,dest.open('a',encoding='utf8') as f:
                    print(json.dumps(row),file=f,flush=True)
                    print(row['case'],row['action'],row['outcome'],flush=True)
        except Exception:
            print('记录失败，需补测。',flush=True)
        return result
    intake.handle=trace
    with start.LocalServer(('127.0.0.1',0),serve_studio.Handler) as server:
        print('仅记录本次合成样例的操作类型、结果、时间和包摘要。请打开 http://127.0.0.1:%s/'%server.server_port,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass

if __name__=='__main__':
    if len(sys.argv) not in (2,3) or len(sys.argv)==3 and sys.argv[2]!='--prepare':raise SystemExit('field_session.py CHECK_FOLDER [--prepare]')
    import check_sourcing
    check_sourcing.verify()
    if len(sys.argv)==3:prepare(Path(sys.argv[1]))
    else:serve(Path(sys.argv[1]))
