from check87 import *
import shutil
def pack(prev,out,zfile):
    here=Path(__file__).resolve().parent
    for n in CASES:verify87(out,n)
    for f in ('00_Muse.txt','01_review.txt'):shutil.copyfile(here/f,out/f)
    for f in ('check_files.py','SOURCES.txt'):shutil.copyfile(prev/f,out/f)
    for directory,files in [('stage4','extract'),('stage56','verify'),('stage7','audit7 native web72 web73'),
        ('stage82','bridge'),('stage83','followup'),('stage84','audit84 web84'),('stage85','gate'),
        ('stage86','native86 batch86'),('stage87','check87 batch87 collect')]:
        target=out/'scripts'/directory;target.mkdir(parents=True,exist_ok=False)
        for name in files.split():shutil.copyfile(here.parent/directory/(name+'.py'),target/(name+'.py'))
    files=sorted(p for p in out.rglob('*') if p.is_file())
    check(not any(p.is_symlink() or '__pycache__' in p.parts for p in files),'UNEXPECTED_FILE')
    manifest=out/'SHA256SUMS.txt'
    check(not manifest.exists(),'OLD_MANIFEST')
    manifest.write_text(''.join(sha(p)+'  '+p.relative_to(out).as_posix()+'\n' for p in files))
    with zipfile.ZipFile(zfile,'x') as z:
        for p in [manifest]+files:z.writestr(zipfile.ZipInfo(p.relative_to(out).as_posix(),(2026,12,18,0,0,0)),p.read_bytes(),compress_type=8)
    with zipfile.ZipFile(zfile) as z:check(z.testzip() is None,'CRC')
    print(zfile.name,len(files)+1,zfile.stat().st_size,sha(zfile))
if __name__=='__main__':pack(*map(Path,sys.argv[1:]))
