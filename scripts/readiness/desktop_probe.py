"""Backward-compatible entry for a discovery-only probe. Never reads the project."""
from pathlib import Path
import argparse,json,subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'brain'))
from desktop98 import report

def probe(exe=None,run=subprocess.run):
    return dict(report('probe',exe=exe,runner=run),projectRead='NOT_RUN')

if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--exe',help='absolute path to installed official binary')
    res=probe(arg.parse_args().exe)
    with open('cli_probe.json','x',encoding='utf-8') as f:
        json.dump(res,f,indent=2)
    print(res['status'],'projectRead=NOT_RUN release=false')
    sys.exit(0 if res['status']=='CLI_CONNECTED_ONLY' else 2)
