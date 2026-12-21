"""Complete a newly generated S8.5 experiment folder using the paired return and S8.4 kit."""
from gate import *
from audit85 import audit
import shutil
def pack(old,ret,out,archive):
    check(not archive.exists(),'ARCHIVE_EXISTS')
    guard=ret/'A83/guard'/GUARD
    check(sha(guard)==DIGEST,'GUARD_SHA')
    check(sha(ret/'LDO2/schematic.enet')==read(out/'matrix.json')['sourceEnetSHA'],'WRONG_CALIBRATION')
    def copy(source,target):
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
    copy(guard,out/'guard'/GUARD)
    copy(old/'S83/snap/index.json',out/'snap/index.json')
    shutil.copytree(old/'S83/ref/guard',out/'ref/guard')
    for name in ('check_files.py','SOURCES.txt'):copy(old/name,out/name)
    for name in ('00_Muse.txt','01_review.txt'):copy(S/'stage85'/name,out/name)
    modules={'stage4':['extract'],'stage56':['verify'],'stage7':['audit7','native','web72','web73'],
        'stage82':['bridge'],'stage83':['followup'],'stage84':['audit84','web84'],'stage85':['gate','audit85','batch85']}
    for folder,names in modules.items():
        for n in names:copy(S/folder/(n+'.py'),out/'scripts'/folder/(n+'.py'))
    ids=sorted(fingerprint(ret/t/'schematic.enet') for t in ['A83/standard','A83/direct','A83/guard','LDO2','NODE4','NODE6'])
    check(len(set(ids))==6,'OLD_PROJECTS')
    (out/'old-projects.json').write_text(json.dumps(ids,indent=2))
    audit(out)
    files=sorted(p for p in out.rglob('*') if p.is_file())
    check(all(not p.is_symlink() and '__pycache__' not in p.parts for p in files),'BUILD_ARTIFACT')
    manifest=out/'SHA256SUMS.txt'
    check(not manifest.exists(),'OLD_MANIFEST')
    manifest.write_text(''.join(sha(p)+'  '+p.relative_to(out).as_posix()+'\n' for p in files))
    with zipfile.ZipFile(archive,'x') as z:
        for f in [manifest]+files:
            z.writestr(zipfile.ZipInfo(f.relative_to(out).as_posix(),(2026,12,18,0,0,0)),f.read_bytes(),compress_type=8)
    with zipfile.ZipFile(archive) as z:check(z.testzip() is None,'ZIP_CRC')
    print(archive.name,len(files),archive.stat().st_size,sha(archive))
if __name__=='__main__':pack(*map(Path,sys.argv[1:]))
