"""Local gate regression using real historical controls. No web acceptance claims."""
import sys,subprocess,tempfile,shutil,json,zipfile
from pathlib import Path
from unittest.mock import patch
import direct813 as v
base,old,native=map(Path,sys.argv[1:])
def run(root,action,code):
    r=subprocess.run([sys.executable,'-B',str(root/'run.py'),action],capture_output=True)
    if r.returncode!=code:raise RuntimeError(r.stdout,r.stderr)
    print(action,code,'OK')
r=v.evaluate(base,old,'PATH')
assert 'HISTORICAL_PROJECT' in r['issues'] and r['nativeChannelMatches']==0 and r['padLinks']==12
assert 'ValueError TITLE' in r['issues']
print('S85 A rejected on old ID, title and channels')
r=v.evaluate(base,native,'PATH')
assert r['nativeChannelMatches']==5 and 'HISTORICAL_PROJECT' in r['issues']
print('S86 native with matched channels still rejected as old and wrong title')
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)/'kit'
    shutil.copytree(base,root)
    run(root,'init',0)
    run(root,'init',1)
    dest=root/'return813'
    run(root,'check',2)
    (dest/'01_review.txt').write_text('LOCAL CONTROL ONLY')
    for key in v.TRIALS:shutil.copytree(native,dest/key,dirs_exist_ok=True)
    r=v.batch(root,dest)
    assert all('DUPLICATE_PROJECT' in q['issues'] for q in r['groups'].values())
    # Exercise the positive branch only in memory using a preverified native fixture.
    with patch.object(v,'name',return_value='CP86_LDO2'),patch.object(v,'fingerprint',return_value='CONTROL_ONLY'):
        r=v.evaluate(root,native,'PATH')
        assert r['decision']=='FILES_MATCH_PENDING_WEB_REVIEW' and r['nativeDRC']=='UNKNOWN' and not r['release'],r['issues']
        test=dest/'PATH'
        f=test/'schematic.enet'
        data=json.loads(f.read_bytes())
        c=next(iter(data['components'].values()))
        c['props']['Channel ID']='CONTROL_ONLY'
        f.write_text(json.dumps(data))
        r=v.evaluate(root,test,'PATH')
        assert r['nativeChannelMatches']==4 and r['decision']=='BLOCKED'
        c['props'].pop('Symbol')
        f.write_text(json.dumps(data))
        assert v.evaluate(root,test,'PATH')['decision']=='BLOCKED'
        (test/'bom.xlsx').unlink()
        assert 'MISSING_OR_INVALID bom.xlsx' in v.evaluate(root,test,'PATH')['issues']
        print('Positive branch in memory, channel, symbol and missing BOM OK')
    run(root,'pack',2)
    result=root/'Muse_return_S813.zip'
    before=result.read_bytes()
    run(root,'pack',1)
    assert before==result.read_bytes()
    with zipfile.ZipFile(result) as z:
        assert not z.testzip() and json.loads(z.read('check.json'))['decision']=='BLOCKED'
    case=next((root/'projects').glob('*.zip'))
    with zipfile.ZipFile(case,'a') as z:z.writestr('extra.bin',b'changed')
    try:v.verify(root)
    except ValueError:pass
    else:raise AssertionError('tamper')
    print('Tamper blocked, partial files preserved, overwrite refused')
