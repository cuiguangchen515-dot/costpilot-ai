"""Only historical/synthetic control flow. Never upload any test output to EDA."""
import json,sys,tempfile,subprocess,zipfile,shutil
from pathlib import Path
import direct814 as app

def run(kit,old,return_b,tmp):
    with zipfile.ZipFile(kit) as z:z.extractall(tmp)
    def cli(cmd,code,contains):
        p=subprocess.run([sys.executable,'-B','run.py',*cmd.split()],cwd=tmp,capture_output=True)
        assert p.returncode==code and contains.encode() in p.stdout,(cmd,p.returncode,p.stdout[-420:],p.stderr)
        print(cmd,code,contains,flush=True)
    cli('init',0,'READY U')
    root=tmp/'return814'
    (root/'01_review.txt').write_text('SIMULATED')
    def mock(c,sync=False,pid=None):
        f=root/c
        title=Path(app.g.read(tmp/'trials.json')[c]['file']).stem
        with zipfile.ZipFile(old/('synced.epro2' if sync else 'before.epro2')) as src,zipfile.ZipFile(f/'before.epro2','w',8) as dest:
            for n in src.namelist():
                body=src.read(n)
                if n=='project2.json':
                    meta=json.loads(body)
                    meta['title']=title
                    body=json.dumps(meta).encode()
                dest.writestr(n.replace(app.g.NAME,title),body)
        for n in ('schematic.enet','pcb.enet'):
            d=app.g.read(old/n)
            if pid!='OLD':d['projectId']='simulation-'+(pid or c)
            if sync and n=='pcb.enet':
                for row in d['components'].values():
                    a=row['props']
                    a['Channel ID']=app.g.parts(old/'schematic.enet')[a['Designator']]['Channel ID']
            (f/n).write_text(json.dumps(d))
        return f
    def reject(label,needle,target='U',step='direct'):
        r=app.evaluate(tmp,root,app.inventory(root),target,step)
        assert r['decision']=='BLOCKED' and any(needle in v for v in r['issues']),(label,r)
        print('REJECT',label)
    def change(p,fn):
        d=app.g.read(p)
        fn(d)
        p.write_text(json.dumps(d))
    def first(d):return next(iter(d['components'].values()))
    f=mock('U',pid='OLD')
    reject('historical','HISTORICAL_PROJECT')
    mock('U')
    change(f/'pcb.enet',lambda d:d.update(projectId='other'))
    reject('mixed','MIXED_PROJECT')
    shutil.copyfile(f/'schematic.enet',f/'pcb.enet')
    reject('scope','PCB_EXPORT_REQUIRED')
    mock('U')
    change(f/'pcb.enet',lambda d:next(iter(first(d)['pinInfoMap'].values())).update(net='wrong'))
    reject('pin','NETS')
    mock('U')
    change(f/'pcb.enet',lambda d:first(d)['props'].update({'Channel ID':'$1ie123'}))
    reject('channel spoof','PCB_EXPORT')
    mock('U')
    cli('direct U',0,'DIRECT_0_OF_5_NEXT_V')
    mock('V',pid='U')
    reject('duplicate ID','DUPLICATE_PROJECT','V')
    mock('V')
    cli('direct V',0,'DIRECT_0_OF_5_NEXT_N')
    mock('N')
    cli('direct N',2,'DIRECT_CHANNEL_MISSING')
    cli('pack',2,'DIRECT_CHANNEL_MISSING')
    dest=tmp/'Muse_return_S814.zip'
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None and json.loads(z.read('check.json'))['release'] is False
    cli('pack',1,'OUTPUT_EXISTS')
    dest.rename(tmp/'negative.zip')
    mock('U',True)
    reject('further trials after hit','STOP_AFTER_HIT','N')
    for c in 'VN':
        for p in (root/c).iterdir():
            if p.name!='rounds.txt':p.unlink()
    source=f/'before.epro2'
    saved=source.read_bytes()
    import io
    with zipfile.ZipFile(io.BytesIO(saved)) as src,zipfile.ZipFile(source,'w',8) as out:
        for n in src.namelist():
            b=src.read(n)
            if n.endswith('.epru'):
                rows=b.decode().splitlines()
                pcb=False
                for i,row in enumerate(rows):
                    if not row.strip():continue
                    h,body=app.g.split_record(row)
                    kind=json.loads(h)['type']
                    if kind=='DOCHEAD':pcb=json.loads(body)['docType']=='PCB'
                    if pcb and kind=='COMPONENT':
                        data=json.loads(body)
                        channel=data['attrs'].pop('Channel ID')
                        rows[i]=h+'||'+json.dumps(data)+'|'
                        break
                b=('\n'.join(rows)+'\n').encode()
            out.writestr(n,b)
    change(f/'pcb.enet',lambda d:next(x['props'] for x in d['components'].values() if x['props']['Channel ID']==channel).update({'Channel ID':''}))
    reject('partly populated channels','PARTIAL_OR_WRONG_CHANNELS')
    mock('U',True)
    cli('direct U',0,'DIRECT_5_OF_5_REPOUR_ONLY')
    cli('pour U',2,'BLOCKED')
    shutil.copyfile(f/'before.epro2',f/'repoured.epro2')
    cli('pour U',0,'TWO_FILLS_RUN_DRC1')
    shutil.copyfile(return_b/'rounds.txt',f/'rounds.txt')
    reject('missing panels','NEED_ONE','U','first')
    for n in ('drc1','drc2','scope1','scope2'):
        (f/(n+'.pdf')).write_bytes(b'%PDF-SIMULATED-'+n.encode()*60)
    cli('first U',0,'DRC1_REPORTED_REOPEN_ONLY')
    for src,dst in [('before.epro2','after.epro2'),('schematic.enet','reopen.enet')]:
        shutil.copyfile(f/src,f/dst)
    shutil.copyfile(return_b/'bom.xlsx',f/'bom.xlsx')
    path=f/'rounds.txt'
    original=path.read_text()
    for field,x in [('saved=YES','NO'),('closedBoth=YES','NO'),('reopenedBoth=YES','NO'),
                    ('checks2=126','125'),('warnings2=0','1'),('errors1=0','1'),('unrouted2=0','1')]:
        path.write_text(original.replace(field,field.split('=')[0]+'='+x))
        reject(field,'','U','finish')
    path.write_text(original.replace('checks2=126','checks2=UNKNOWN'))
    cli('finish U',0,app.PENDING)
    path.write_text(original)
    cli('finish U',0,app.COMPLETE)
    cli('pack',0,app.COMPLETE)
    with zipfile.ZipFile(dest) as z:
        r=json.loads(z.read('check.json'))
        assert z.testzip() is None and r['release'] is False and r['nativeDRC']=='UNVERIFIED'
    print('SIMULATION_OK JLC_NOT_RUN release=false')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        run(*map(Path,sys.argv[1:]),Path(folder))
