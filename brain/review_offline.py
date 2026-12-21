"""Read only. Check Muse's offline reply against fresh local tool dispatches."""
import sys
import io
import re
import zipfile
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from acceptance import DIGEST, data, digest, check_case, quote_probes
from core_tools import HERE, list_circuits
from dispatcher import Dispatcher
from providers import strict, Mock, reply

def require(ok,reason):
    if not ok:raise ValueError(reason)

def contents(src,limit):
    with zipfile.ZipFile(src) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and sum(x.file_size for x in z.infolist())<=limit,'ARCHIVE')
        return {n:z.read(n) for n in names}

def stable(obj):
    if isinstance(obj,list):return [stable(x) for x in obj]
    if isinstance(obj,dict):
        return {k:stable(v) for k,v in obj.items() if k not in ('ms','sha256')}
    return obj

def review(path):
    files=contents(path,8_000_000)
    manifest=files.pop('SHA256SUMS.txt').decode().splitlines()
    require(sorted(manifest)==sorted(digest(v)+'  '+k for k,v in files.items()),'HASH')
    report=strict(files.pop('report.json'))
    require(report['mode']=='OFFLINE_SCRIPTED' and report['provider']=='mock' and
            report['casesSHA256']==DIGEST==digest((HERE/'demands.json').read_bytes()),'CASES')
    require(report['release'] is False and report['decision']=='MOCK_MATCH' and
            report['nativeDRC']=='NOT_RUN' and report['S813']=='BLOCKED','DECISION')
    require(report['regression']['passed'] is True and report['regression']['run']>=23 and
            report['regression']['failed']==[] and report['catalog']==list_circuits(),'REGRESSION')
    require(len(files)==report['generated']==5 and len(report['results'])==report['passed']==10,'COUNT')
    with TemporaryDirectory() as td:
        root=Path(td)
        require(stable(report['quoteChecks'])==stable(quote_probes(root)),'COST')
        for entry,case,fixture in zip(report['results'],data('demands.json'),data('fixtures.json'),strict=True):
            r=entry['result']
            require(entry['case']==case['case'] and entry['passed'] is True and check_case(case,r),'CASE')
            token='0'*10
            if 'file' in r:
                name=r['file']
                require(re.fullmatch(r'CPAI1_[A-Z0-9]+_[a-f0-9]{10}\.epro2',name),'NAME')
                token=Path(name).stem.split('_')[-1]
                raw=files.pop(name)
                require(digest(raw)==r['sha256'],'PROJECT_HASH')
            with patch('core_tools.secrets.token_hex',return_value=token):
                actual=Dispatcher(root).ask(Mock(reply(*fixture)),case['text'])
            require(stable(actual)==stable(r),'REPLAY')
            if 'file' in r:
                require(contents(root/name,12_000_000)==contents(io.BytesIO(raw),12_000_000),'PROJECT')
        require(not files,'UNEXPECTED_FILES')

if __name__=='__main__':
    try:review(Path(sys.argv[1]))
    except Exception:sys.exit('BLOCKED. Check original files and report.')
    print('OFFLINE_REPLAY_MATCH 10/10 projects=5 nativeDRC=NOT_RUN release=false')
