from emit import *
from concurrent.futures import ProcessPoolExecutor
def build(args):
    case,layers,out,router=args
    p=out/(case+str(layers))
    if case=='LDO':
        subprocess.run([sys.executable,str(HERE/'direct.py'),str(out)],check=True)
    else:
        d=route(case,layers,router)
        emit(d,p);run(p)
    cam(p)
    return p.name
if __name__=='__main__':
    out=Path(sys.argv[1]).resolve();out.mkdir(exist_ok=False)
    router=out/'router'
    subprocess.run(['g++','-O3','-std=c++17',str(HERE/'router.cpp'),'-o',str(router)],check=True)
    jobs=[(c,l,out,router) for c in ['NODE','ADC','BUS'] for l in (4,6)]+[('LDO',2,out,router)]
    with ProcessPoolExecutor(4) as pool:
        for k in pool.map(build,jobs):print('Built',k,flush=True)
    router.unlink()
