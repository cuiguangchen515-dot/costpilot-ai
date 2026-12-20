"""Capability discovery only. No open, invoke, session enumeration, mode change or project path."""
from pathlib import Path
import argparse,json,shutil,subprocess,sys,re

def probe(exe=None,run=subprocess.run):
    result=dict(status='CLI_NOT_FOUND',release=False,projectRead='NOT_RUN',calls=[])
    candidate=exe or shutil.which('lceda-pro') or shutil.which('easyeda-pro')
    if not candidate:
        return result
    path=Path(candidate).resolve()
    if path.name.lower() not in {'lceda-pro','easyeda-pro','lceda-pro.exe','easyeda-pro.exe'} or not path.is_file():
        result['status']='UNEXPECTED_EXECUTABLE'
        return result
    for op,cmd in [('help',['--help']),('doctor',['doctor']),('project_api',['doc','api','--class-name','DMT_Project'])]:
        item={'command':op,'ok':False}
        result['calls'].append(item)
        try:
            r=run([str(path),*cmd],capture_output=True,timeout=20,check=False)
            item['exit']=r.returncode
            raw=r.stdout.decode('utf-8-sig',errors='replace')
            if op=='help':
                v=re.search(r'\b\d+\.\d+\.\d+\b',raw)
                result['version']=v[0] if v else 'UNKNOWN'
                item['ok']=r.returncode==0 and 'doctor' in raw and 'doc' in raw
            elif r.returncode==0:
                envelope=json.loads(raw)
                item['ok']=isinstance(envelope,dict) and envelope.get('ok') is True and bool(envelope.get('value'))
                if op=='project_api':
                    item['ok']=item['ok'] and 'DMT_Project' in json.dumps(envelope.get('value'))
        except (ValueError,OSError,subprocess.TimeoutExpired) as e:
            item['problem']=type(e).__name__
    result['status']='CLI_DISCOVERY_ONLY' if all(c['ok'] for c in result['calls']) else 'INCONCLUSIVE'
    return result

if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--exe',help='absolute path to installed official binary')
    res=probe(arg.parse_args().exe)
    with open('cli_probe.json','x',encoding='utf-8') as f:
        json.dump(res,f,indent=2)
    print(res['status'],'projectRead=NOT_RUN release=false')
    sys.exit(0 if res['status']=='CLI_DISCOVERY_ONLY' else 2)
