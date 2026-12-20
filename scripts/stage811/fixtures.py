import re,shutil,zipfile,sys
from pathlib import Path
base,out=map(Path,sys.argv[1:])
out.mkdir(exist_ok=True,parents=True)
for folder,ext,target in [('baseline','zip','A_original.zip'),('clean','epro2','B_clean.epro2'),('clean','zip','C_clean.zip')]:
    src,=(base/folder/'BUS4').glob('*.'+ext)
    shutil.copyfile(src,out/target)
with zipfile.ZipFile(out/'C_clean.zip') as z:
    board,=(p for p in z.namelist() if p.endswith('.kicad_pcb'))
    raw=z.read(board)
edited,n=re.subn(rb'(\(segment\s+\(start [^)]+\)\s+\(end [^)]+\)\s+\(width )0\.2\)',rb'\g<1>0.21)',raw,count=1)
if n!=1: raise SystemExit('NO_WIDTH_SAMPLE')
(out/'D_width.kicad_pcb').write_bytes(edited)
