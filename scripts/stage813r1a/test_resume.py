"""Temporary controls only. Never send synthetic files to the editor."""
import sys,shutil,tempfile,json,zipfile,subprocess
from pathlib import Path
import resume as a
from test_r1 import simulate,write_csv

def mock_rebuild(original,reference,out):
    # In memory, replace the two cache bodies only, then make a temporary test file.
    g=a.g
    expected=dict(g.items(g.pcb_of(g.docs(reference)),'POURED'))
    with zipfile.ZipFile(original) as src,zipfile.ZipFile(out,'w') as dest:
        for name in src.namelist():
            b=src.read(name)
            if name.endswith('.epru'):
                data=[]
                for line in b.decode().splitlines():
                    h,body=g.split_record(line)
                    obj=json.loads(h)
                    if obj['type']=='POURED':
                        line=h+'||'+json.dumps(expected[obj['id']])+'|'
                    data.append(line)
                b=('\n'.join(data)+'\n').encode()
            dest.writestr(name,b)

def test(delivery,orig,old,bom):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        with zipfile.ZipFile(delivery) as z:z.extractall(root)
        def cmd(action,code):
            r=subprocess.run([sys.executable,'-B','run.py',action],cwd=root,capture_output=True)
            assert r.returncode==code,(r.stdout,r.stderr)
            print('CLI',action,code)
        cmd('init',0)
        f=root/'return813R1a'
        def step(stage,want,issue=''):
            r=a.review(root,f,stage)
            print(stage,r['decision'],r['issues'])
            assert r['decision']==want and issue in str(r['issues']),r
        for n in ['before.epro2','pcb.enet','schematic.enet']:shutil.copyfile(orig/n,f/n)
        step('resume',a.READY)
        cmd('resume',0)
        for n in ['pcb.enet','schematic.enet']:
            obj=a.g.read(f/n);obj['projectId']='control-only'
            (f/n).write_text(json.dumps(obj))
        step('resume','BLOCKED','NOT_ORIGINAL_PROJECT')
        for n in ['pcb.enet','schematic.enet']:shutil.copyfile(orig/n,f/n)
        p=f/'repoured.epro2'
        src=f/'before.epro2'
        shutil.copyfile(src,p)
        step('repour','BLOCKED','STALE')
        step('preview','BLOCKED','STALE')
        for k in ('PATH','SHEET','BOTH'):
            mock_rebuild(src,old/k/'after.epro2',p)
            step('repour','TWO_FILLS_MATCH_RUN_DRC')
        step('gate','BLOCKED','FILL_NUMBERS')
        form='checks=126\nerrors=1\nspacing=0\nother=0\nnetMismatch=1\nwarnings=0\nunrouted=0\n'
        for key in form.splitlines():
            (f/'clearance.txt').write_text(form.replace(key,key+'1'))
            step('gate','BLOCKED','DRC_NOT_CLEAR')
        (f/'clearance.txt').write_text(form)
        step('gate',a.PERMIT)
        c=a.g.read(root/'evidence.json')['channels']
        rows=[['✓','修改属性',r+':通道ID','',v,'']for r,v in c.items()]
        write_csv(f/'changes.csv',rows+[['✓','修改网络','U1:2','VOUT','GND']])
        step('preview','BLOCKED','PREVIEW_NOT_EXACT')
        write_csv(f/'changes.csv',rows)
        step('preview',a.g.READY)
        for kind in ('RULE','LINE','VIA','PAD_NET','POLY'):
            simulate(p,f/'synced.epro2',c,kind)
            step('applied','BLOCKED','DRIFT')
        simulate(p,f/'synced.epro2',c)
        step('applied','SYNC_MATCH_5_OF_5')
        shutil.copyfile(f/'synced.epro2',f/'after.epro2')
        shutil.copyfile(f/'schematic.enet',f/'reopen.enet')
        (f/'01_review.txt').write_text('synthetic test only')
        shutil.copyfile(old/'BOTH/bom.xlsx',f/'bom.xlsx')
        step('check','BLOCKED','BOM_FLAGS')
        shutil.copyfile(bom,f/'bom.xlsx')
        step('check',a.g.PENDING)
        cmd('pack',0);cmd('pack',1)
        print('R1a TEST DOUBLES ONLY. Native DRC NOT_RUN. release=false')
if __name__=='__main__':test(*map(Path,sys.argv[1:]))
