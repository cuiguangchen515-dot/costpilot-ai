"""Launch one local review job without Python networking or arbitrary children."""
import os,runpy,subprocess,sys
from pathlib import Path

def permitted_engine(exe,argv,cwd,spice,windows):
    if not spice or not Path(spice).is_absolute() or not Path(spice).is_file():
        return False
    # Windows CreateProcess may take its executable from argv[0]. In that
    # case the audit event has exe=None. Match the entire line, including
    # the absolute application path and the fixed batch-mode arguments.
    expected=[spice,'-n','-b','test.cir']
    if argv!=(subprocess.list2cmdline(expected) if windows else expected):return False
    if exe is None:
        if not windows:return False
    elif Path(os.fsdecode(exe)).resolve()!=Path(spice).resolve():
        return False
    return bool(cwd and (Path(cwd)/'test.cir').is_file())

def guard(event,args):
    if event.startswith(('socket.','os.system','os.startfile','os.spawn','os.posix_spawn','os.exec','ctypes.dlopen')):
        raise RuntimeError('Offline review blocked '+event)
    if event=='subprocess.Popen':
        exe,argv,cwd,_=args
        spice=os.environ.get('NGSPICE_BIN')
        if not permitted_engine(exe,argv,cwd,spice,os.name=='nt'):
            raise RuntimeError('Offline review permits only local ngspice test.cir')

if __name__=='__main__':
    job=Path(sys.argv[1]).resolve()
    if not job.is_relative_to(Path(__file__).resolve().parent) or job.suffix!='.py':
        raise SystemExit('Invalid review script')
    sys.argv=sys.argv[1:]
    sys.addaudithook(guard)
    runpy.run_path(str(job),run_name='__main__')
