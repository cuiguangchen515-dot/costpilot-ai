"""Build the resume-only kit from the previously verified R1 inputs and local source."""
from pathlib import Path
import shutil,sys
from diagnosis import analyze,json

def build(kit,original,history,out):
    here=Path(__file__).resolve().parent
    out.mkdir()
    shutil.copytree(kit/'scripts',out/'scripts')
    shutil.copytree(kit/'proof',out/'proof')
    for n in ('check_files.py','SOURCES.txt'):
        shutil.copyfile(kit/n,out/n)
    for n in ('00_Muse.txt','01_review.txt','clearance.txt','run.py'):
        shutil.copyfile(here/n,out/n)
    target=out/'scripts/stage813r1a'
    target.mkdir()
    for n in ('diagnosis.py','resume.py'):
        shutil.copyfile(here/n,target/n)
    (out/'evidence.json').write_text(json.dumps(analyze(original,history,kit),indent=2))
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
