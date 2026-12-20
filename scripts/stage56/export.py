from pathlib import Path
import subprocess,json,shutil,sys
from board import build
from verify import cross,read,sha,verify
here=Path(__file__).resolve().parent
def main(s4,out):
    out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(here.parents[1]/'frontend/src/pcb/cases.json',out/'cases.json')
    for tag in ['3V3','1V8','555','555-4L']:
        name=tag.split('-')[0];folder=out/tag
        build(s4/(name+'.json'),folder,tag.endswith('-4L'))
        def cli(*args):
            subprocess.run(['kicad-cli','pcb',*args,'review.kicad_pcb'],check=True,cwd=folder)
        cli('drc','--refill-zones','--save-board','--format','json','-o','drc.json','--exit-code-violations')
        cli('drc','--all-track-errors','--format','json','-o','reopen.json','--exit-code-violations')
        layers='F.Cu,B.Cu,F.Paste,F.Mask,B.Mask,F.Silkscreen,Edge.Cuts'+(',In1.Cu,In2.Cu' if tag.endswith('-4L') else '')
        cli('export','gerbers','--no-protel-ext','--use-drill-file-origin','-o','cam/','-l',layers)
        cli('export','drill','--drill-origin','plot','-o','cam/')
        cli('export','pos','--format','csv','--units','mm','--use-drill-file-origin','--side','front','-o','CPL.csv')
        cli('export','ipcd356','-o','nets.d356')
        (folder/'review.kicad_prl').unlink(missing_ok=True)
        print(cross(folder,next(b for b in read(out/'cases.json') if b['name']==name)))
    (out/'manifest.json').write_text(json.dumps({p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob('*')) if p.is_file()},indent=2))
    print(verify(out))
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
