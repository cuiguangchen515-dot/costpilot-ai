"""Read a saved folder snapshot or compare an explicitly selected live PCB. No writes to EDA."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

from folder98 import Stop,need,parse,scan,compare

# No source text, path, command or arbitrary JS is taken from the model or from the project.
READ_PCB = """
const focus = async () => {
  const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  const project = await eda.dmt_Project.getCurrentProjectInfo();
  if (!doc || doc.documentType !== 3 || doc.uuid !== __CLI__.args.pcb ||
      !project || !project.uuid || project.uuid !== doc.parentProjectUuid) return null;
  return [doc.uuid, doc.tabId, project.uuid];
};
const first = await focus();
if (!first) return {state:'WRONG_DOCUMENT'};
const components = await eda.pcb_PrimitiveComponent.getAll();
const refs = components.map(c => c.getState_Designator());
const nets = await eda.pcb_Net.getAllNetsName();
const lines = await eda.pcb_PrimitiveLine.getAll();
const vias = await eda.pcb_PrimitiveVia.getAll();
if (JSON.stringify(first) !== JSON.stringify(await focus())) return {state:'CHANGED_FOCUS'};
if (![lines,vias,nets].every(Array.isArray)) return {state:'API_SHAPE'};
return {state:'READ',refs,nets,tracks:lines.length,vias:vias.length};
""".strip()

def discover(exe=None):
    if exe:
        path=Path(exe)
        need(path.is_absolute(),'ABSOLUTE_EXE_REQUIRED')
    else:
        name=shutil.which('lceda-pro') or shutil.which('easyeda-pro')
        if not name and sys.platform=='win32':
            name=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'lceda-pro'/'lceda-pro.exe'
        if not name or not Path(name).is_file():return None
        path=Path(name)
    need(path.name.lower() in ('lceda-pro','lceda-pro.exe','easyeda-pro','easyeda-pro.exe')
         and path.is_file() and path.resolve().parent!=Path.cwd().resolve(),'UNEXPECTED_EXECUTABLE')
    return str(path.absolute())

def call(exe,opts,runner=subprocess.run):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('DEEPSEEK_','COSTPILOT_','OPENAI_'))}
    p=runner([exe,*opts],capture_output=True,timeout=35,check=False,env=env,shell=False)
    need(p.returncode==0,'CLI_EXIT')
    need(0<len(p.stdout)<=2_000_000,'CLI_REPLY_SIZE')
    out=parse(p.stdout.decode('utf-8-sig'))
    need(isinstance(out,dict) and out.get('ok') is True and type(out.get('value'))==(list if opts==['session','list'] else dict),'CLI_REPLY')
    return out['value']

def probe(exe=None,runner=subprocess.run):
    binary=discover(exe)
    if binary is None:return 'CLI_NOT_FOUND'
    doctor=call(binary,['doctor'],runner)
    if doctor.get('connected') is False:return 'NO_EDITOR'
    need(doctor.get('connected') is True,'DOCTOR_SHAPE')
    need(doctor.get('versionMatch') is True,'VERSION_UNCONFIRMED')
    api=call(binary,['doc','api','--class-name','DMT_Project'],runner)
    need(api.get('callPath')=='dmt_Project' and any(
        isinstance(m,dict) and m.get('name')=='getCurrentProjectInfo' for m in api.get('methods',[])),'PROJECT_API')
    return 'CLI_CONNECTED_ONLY'

def select(exe,index,runner=subprocess.run):
    # Opt-in local matching only. Discard the entire list, including titles and other paths.
    sessions=call(exe,['session','list'],runner)
    def norm(p):
        return os.path.normcase(os.path.normpath(str(p)))
    candidates=[s['sessionId'] for s in sessions if isinstance(s,dict) and
                s.get('status')=='alive' and isinstance(s.get('path'),str)
                and norm(s['path'])==norm(Path(index).absolute())]
    need(len(candidates)==1,'SESSION_NOT_UNIQUE')
    return candidates[0]

def invoke(exe,session,data,runner=subprocess.run):
    need(isinstance(session,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}',session),'SESSION')
    need(data['state']=='FOLDER_READ','NO_PCB')
    r=call(exe,['invoke','--session',session,'--code',READ_PCB,'--args',
                json.dumps({'pcb':data['uid']},separators=(',',':')),'--timeout','20000'],runner)
    need(r.get('state')=='READ','FOCUS_OR_API')
    for k,vals in [('refs',data['signature']['parts']),('nets',data['signature']['nets'])]:
        need(type(r.get(k))==list and all(type(x)==str for x in r[k])
             and sorted(r[k])==sorted(vals),'LIVE_'+k.upper())
    for k in ('tracks','vias'):
        need(type(r.get(k))==int and r[k]==data['report'][k],'LIVE_'+k.upper())
    return 'LIVE_PCB_SUMMARY_MATCH'

def report(mode,idx=None,reference=None,exe=None,session=None,runner=subprocess.run):
    out=dict(version='S9.8',mode=mode,release=False,nativeDRC='NOT_RUN',cli='NOT_RUN',
             folder='NOT_RUN',reference='NOT_RUN',live='NOT_RUN')
    try:
        need(mode in ('probe','read','live'),'MODE')
        if mode in ('probe','live'):
            out['cli']=probe(exe,runner)
            if mode=='probe' or out['cli']!='CLI_CONNECTED_ONLY':
                return dict(out,status=out['cli'])
        data=scan(idx)
        out.update(folder=data['state'],counts=data['report'])
        need(data['state']!='EMPTY','EMPTY')
        if reference:
            raw=Path(reference)
            need(raw.suffix.lower()=='.epro2' and raw.stat().st_size<=32_000_000,'REFERENCE')
            out['referenceSha256']=hashlib.sha256(raw.read_bytes()).hexdigest()
            out['reference']=compare(data,raw)
            need(hashlib.sha256(raw.read_bytes()).hexdigest()==out['referenceSha256'],'REFERENCE_CHANGED')
        status=out['reference'] if reference else data['state']
        if mode=='live':
            need(bool(reference),'REFERENCE_REQUIRED')
            binary=discover(exe)
            if session=='auto':
                session=select(binary,idx,runner)
            status=invoke(binary,session,data,runner)
        need(scan(idx)['digest']==data['digest'],'SNAPSHOT_CHANGED')
        if mode=='live':out['live']=status
        return dict(out,status=status)
    except Stop as e:
        return dict(out,status='BLOCKED',reason=str(e))
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError,
            RecursionError,zipfile.BadZipFile,RuntimeError,subprocess.SubprocessError) as e:
        return dict(out,status='BLOCKED',reason=type(e).__name__)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['probe','read','live'])
    ap.add_argument('--index',type=Path)
    ap.add_argument('--reference',type=Path)
    ap.add_argument('--exe')
    ap.add_argument('--session')
    args=ap.parse_args()
    if args.mode!='probe' and not args.index:ap.error('--index required')
    if args.mode=='live' and not (args.session and args.reference):ap.error('--session and --reference required')
    if args.mode!='live' and args.session:ap.error('session only for live')
    if args.mode=='probe' and (args.index or args.reference):ap.error('probe takes no project')
    r=report(args.mode,args.index,args.reference,args.exe,args.session)
    print(json.dumps(r,sort_keys=True,ensure_ascii=True))
    return 0 if r['status'] in ('FOLDER_READ','PCB_FIELDS_MATCH','CLI_CONNECTED_ONLY','LIVE_PCB_SUMMARY_MATCH') else 2

if __name__=='__main__':sys.exit(main())
