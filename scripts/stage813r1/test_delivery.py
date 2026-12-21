"""Exercise the delivered package in an empty folder and reject replay of an earlier project."""
import json,sys,subprocess,tempfile,shutil,hashlib,zipfile
from pathlib import Path

def test(package,history):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        with zipfile.ZipFile(package) as z:
            assert not z.testzip()
            z.extractall(base)
        def cmd(arg,expect,marker):
            run=subprocess.run([sys.executable,'-B','run.py',arg],cwd=base,capture_output=True)
            assert run.returncode==expect and marker.encode() in (run.stdout+run.stderr),(run.stdout,run.stderr)
            print(arg,expect,marker)
        cmd('init',0,'READY')
        cmd('init',1,'FileExistsError')
        folder=base/'return813R1'
        cmd('pack',2,'MISSING_OR_INVALID')
        output=base/'Muse_return_S813R1.zip'
        assert output.is_file()
        output.rename(base/'empty.zip')
        for path in (history/'BOTH').iterdir():
            shutil.copyfile(path,folder/path.name)
        cmd('source',2,'TITLE')
        cmd('pack',2,'BLOCKED')
        with zipfile.ZipFile(output) as z:
            assert not z.testzip()
            for row in z.read('SHA256SUMS.txt').decode().splitlines():
                digest,name=row.split('  ')
                assert hashlib.sha256(z.read(name)).hexdigest()==digest
            r=json.loads(z.read('check.json'))
            assert r['observed']['before.epro2']['channels']==0
            assert r['observed']['schematic.enet']['profile']=='PCB_LIKE'
            assert len(r['observed']['convertMissing'])==5
            assert r['release'] is False
        saved=output.read_bytes()
        cmd('pack',1,'OUTPUT_EXISTS')
        assert saved==output.read_bytes()
        with (base/'projects'/'CP813R1_LDO_401c4c4c.zip').open('ab') as f:f.write(b'changed')
        cmd('preview',1,'MISSING_OR_CHANGED')
        print('No EDA access. No changes to original evidence.')

if __name__=='__main__':test(*map(Path,sys.argv[1:]))
