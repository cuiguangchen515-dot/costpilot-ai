"""Build all 12 engineering fixtures from requests, including validation and model logs."""
import sys,subprocess
from pathlib import Path
from generate import *
from variation import verify_variations
from build import write,run
from publish import freeze
from exchange import package
from sim import simulate
def main(out):
    out.mkdir(parents=True,exist_ok=False)
    (out/'exchange').mkdir()
    for i,group in enumerate([[generate(q) for q in specs],verify_variations()],1):
        tag=f'pass{i}';dest=out/tag
        source=out/(tag+'.json');save(source,group)
        plans=out/(tag+'-plans')
        subprocess.run(['node',str(HERE/'solve.cjs'),str(source),str(plans)],check=True)
        for b in group:
            n=b['name'];p=dest/n
            write(read(plans/(n+'.json')),p)
            print(run(p,b));simulate(b,p)
            if i==1:package(p,out/'exchange')
        save(out/(tag+'-audit.json'),freeze(dest))
if __name__=='__main__':main(Path(sys.argv[1]).resolve())
