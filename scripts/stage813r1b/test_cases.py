"""Offline tests. Synthetic artifacts exercise software branches only."""
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from continuation import g, snapshot, review


def alter(original, dest, kind, fn, key=None):
    done=False
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(dest,'w',8) as out:
        for n in src.namelist():
            raw=src.read(n)
            if n.endswith('.epru'):
                lines=raw.decode().splitlines(keepends=True)
                pcb=False
                for i,row in enumerate(lines):
                    if not row.strip():
                        continue
                    h,s=g.split_record(row.rstrip('\r\n'))
                    t=json.loads(h)['type']
                    if t=='DOCHEAD':
                        pcb=json.loads(s)['docType']=='PCB'
                    if pcb and t==kind and (not key or json.loads(s).get('key')==key):
                        body=json.loads(s)
                        fn(body)
                        lines[i]=h+'||'+json.dumps(body)+'|\n'
                        done=True
                        break
                raw=''.join(lines).encode()
            out.writestr(n,raw)
    assert done


def tests(kit,ret,bom,base):
    with zipfile.ZipFile(kit) as z:
        z.extractall(base)
    def cli(step,rc,needle):
        r=subprocess.run([sys.executable,'-B','run.py',step],cwd=base,capture_output=True,text=True)
        assert r.returncode==rc and needle in r.stdout,(step,r.stdout,r.stderr)
        print(step,rc,needle)
    cli('init',0,'READY')
    f=base/'return813R1b'
    cur=f/'current.epro2'
    net=f/'schematic.enet'
    original=ret/'synced.epro2'
    shutil.copyfile(original,cur)
    shutil.copyfile(ret/'schematic.enet',net)
    cli('resume',0,'SYNCED_SNAPSHOT_MATCH_RUN_DRC1')
    blocked={}
    def reject(name,proj=cur,en=net):
        try:
            snapshot(base,proj,en)
        except ValueError as e:
            blocked[name]=str(e)
        else:
            raise AssertionError(name)
    reject('pre-sync',ret/'repoured.epro2')
    reject('pre-repour',ret/'before.epro2')
    reject('wrong scope',cur,ret/'pcb.enet')
    edits=[
        ('missing channel','COMPONENT',lambda x:x['attrs'].pop('Channel ID')),
        ('swapped channel','COMPONENT',lambda x:x['attrs'].update({'Channel ID':'$1ie99'})),
        ('unexpected DeviceName','COMPONENT',lambda x:x['attrs'].update(DeviceName='wrong')),
        ('pinSwap','COMPONENT',lambda x:x.update(pinSwap=True)),
        ('subprecision move','COMPONENT',lambda x:x.update(x=x['x']+0.000001)),
        ('group','COMPONENT',lambda x:x.update(groupId=2)),
        ('pad net','PAD_NET',lambda x:x.update(padNet='OTHER')),
        ('pad data','PAD_NET',lambda x:x.update(attrsMap={'foo':1})),
        ('silk','ATTR',lambda x:x.update(valueVisible=False),'Designator'),
        ('silk zIndex','ATTR',lambda x:x.update(zIndex=2),'Designator'),
        ('supplier','ATTR',lambda x:x.update(value='X'),'Supplier'),
        ('trace','LINE',lambda x:x.update(startX=x['startX']+1)),
        ('via','VIA',lambda x:x.update(holeDiameter=9)),
        ('rule','RULE',lambda x:x.update(ruleState='EDIT')),
        ('fill','POURED',lambda x:x.update(pourFill=[])),
    ]
    for name,*args in edits:
        alter(original,cur,*args)
        reject(name)
    shutil.copyfile(original,cur)
    print('project rejects',len(blocked),json.dumps(blocked,ensure_ascii=False))
    cli('first',2,'BLOCKED')
    cli('pack',2,'BLOCKED')
    dest=base/'Muse_return_S813R1b.zip'
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None and json.loads(z.read('check.json'))['decision']=='BLOCKED'
    cli('pack',1,'OUTPUT_EXISTS')
    dest.rename(base/'partial.zip')
    print('SIMULATION ONLY, borrowed historical BOM and placeholder evidence, no web DRC')
    form=f/'rounds.txt'
    data={k:('YES' if k.startswith(('silk','full','closed','saved','reopened')) else
          'UNKNOWN' if k.startswith('checks') else '0') for k in [v.split('=')[0] for v in form.read_text().splitlines()]}
    def write():
        form.write_text(''.join(f'{k}={v}\n' for k,v in data.items()))
    write()
    for stem in ('scope1','scope2','drc1','drc2'):
        (f/(stem+'.pdf')).write_bytes(b'%PDF-test-placeholder-'+stem.encode()*52)
    cli('first',0,'DRC1_ZERO_REPORTED_REOPEN_ONLY')
    shutil.copyfile(original,f/'after.epro2')
    shutil.copyfile(net,f/'reopen.enet')
    shutil.copyfile(bom,f/'bom.xlsx')
    (f/'01_review.txt').write_text('SIMULATED ONLY')
    cli('check',0,'FILES_MATCH_PENDING_COUNT_EVIDENCE')
    for field,bad in [('closedBoth','NO'),('full1','NO'),('errors1','1'),('warnings2','1'),
                      ('unrouted2','1'),('checks2','125'),('netMismatch1','1'),('silk','NO')]:
        old=data[field]
        data[field]=bad
        write()
        assert review(base,f,'check')['decision']=='BLOCKED',field
        data[field]=old
    data.update(checks1='126',checks2='126')
    write()
    for name in ('scope1.pdf','drc2.pdf','after.epro2','bom.xlsx'):
        missing=f/name
        missing.rename(base/name)
        assert review(base,f,'check')['decision']=='BLOCKED'
        (base/name).rename(missing)
    print('form and missing evidence rejects',12)
    cli('pack',0,'FILES_MATCH_PENDING_WEB_REVIEW')
    with zipfile.ZipFile(dest) as z:
        r=json.loads(z.read('check.json'))
        assert r['release'] is False and r['nativeDRC']=='UNVERIFIED' and z.testzip() is None
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            h,n=line.split('  ',1)
            assert g.hashlib.sha256(z.read(n)).hexdigest()==h
    print('OFFLINE_OK nativeDRC=NOT_RUN release=false')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        tests(*map(Path,sys.argv[1:]),Path(d))
