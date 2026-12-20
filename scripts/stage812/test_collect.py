import shutil,subprocess,sys,tempfile,json,zipfile
from pathlib import Path
kit,downloads=map(Path,sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)/'kit'
    shutil.copytree(kit,base)
    folder=base/'return812'
    folder.mkdir()
    (folder/'01_review.txt').write_text('QA ONLY')
    for file in ('prefix','pad','fields','channel'):
        shutil.copyfile(downloads/(file+'.json'),folder/(file+'.json'))
    dest=base/'Muse_return_S812.zip'
    def run(expected):
        r=subprocess.run([sys.executable,str(base/'collect812.py')],capture_output=True)
        if expected!=r.returncode:raise RuntimeError(r)
        with zipfile.ZipFile(dest) as z:
            data=json.loads(z.read('check.json'))
            print(expected,data['decision'],data['issues'])
            if (not expected)!=(not data['issues']):raise ValueError(data)
    run(0)
    before=dest.read_bytes()
    r=subprocess.run([sys.executable,str(base/'collect812.py')],capture_output=True)
    if not r.returncode or before!=dest.read_bytes():raise ValueError('overwrite')
    print('EXISTING ZIP PRESERVED')
    dest.unlink()
    (folder/'fields.json').unlink()
    run(2)
    dest.unlink()
    shutil.copyfile(folder/'channel.json',folder/'fields.json')
    run(2)
    dest.unlink()
    (folder/'fields.json').write_text('{"x":1,"x":2}')
    run(2)
