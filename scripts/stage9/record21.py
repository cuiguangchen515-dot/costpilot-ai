"""Verify a local CP21 record and restore its exact embedded project(s) to a new folder."""
import base64
import json
import re
import secrets
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from accept18 import ROOT, c, need, materials99
from providers import strict


def verify(path):
    need(path.is_file() and path.stat().st_size<=3000000,'RECORD_SIZE')
    data=strict(path.read_bytes())
    need(data['format'] in ('CP21_RECORD','CP24_RECORD') and data['release'] is False,'FORMAT')
    projects=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for row in [data]+([data['pair']] if 'pair' in data else []):
            entry=row['project']
            name=entry['file']
            need(re.fullmatch(r'[a-zA-Z0-9_-]+\.epro2',name) is not None,'FILE')
            output=root/name
            raw=base64.b64decode(entry['archive'],validate=True)
            with output.open('xb') as f:
                f.write(raw)
            need(c.bridge.sha(output)==entry['sha256']==row['book']['sha256'],'DIGEST')
            with zipfile.ZipFile(output) as z:
                need(len(z.infolist())==2 and set(z.namelist())=={'project2.json',output.stem+'.epru'}
                     and sum(i.file_size for i in z.infolist())<16000000 and not z.testzip(),'PROJECT')
            doc=c.docs(output)
            need(materials99.inspect(doc,'RECORD')['rows']==entry['rows'],'MATERIALS')
            projects.append((name,raw))
        if data['format']=='CP24_RECORD' and data.get('origin'):
            ref=data['origin']
            need(ref['design']=='MATCH' and ref['nativeDRC']=='NOT_INHERITED','ORIGIN')
            doc=c.docs(root/projects[0][0])
            board=c.bridge.pcb_of(doc)
            layers=sum(v['use'] and v['layerType'] in ('TOP','BOTTOM','SIGNAL') for _,v in c.items(board,'LAYER'))
            family={25:'ADC',42:'NODE'}.get(len(c.attrs(board)))
            need(family and ref['profile']==family+str(layers) and ref['pins']==len(c.pin_map(board)),'PROFILE')
        # Pass the already parsed JSON and use only our local calculator.
        record=root/'input.json'
        record.write_bytes(json.dumps(data,ensure_ascii=False).encode())
        subprocess.run(['node',str(ROOT/'scripts/stage9/test_receipt21.mjs'),'record',str(record)],check=True)
    return projects


if __name__=='__main__':
    projects=verify(Path(sys.argv[1]).resolve())
    d=ROOT/'results'/('record_'+secrets.token_hex(5))
    d.mkdir(parents=True,exist_ok=False)
    for name,raw in projects:
        with (d/name).open('xb') as f:
            f.write(raw)
    print('MATCH',len(projects),'project(s) restored to',d,'| nativeDRC=NOT_RUN release=false')
