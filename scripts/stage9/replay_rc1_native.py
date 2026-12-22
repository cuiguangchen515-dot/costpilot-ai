"""Replay a reviewed RC1 archive pair, never infer DRC for a new project."""
import argparse
from hashlib import sha256
from pathlib import Path
import json
import sys
import tempfile
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'/'stage9'))
import check_rc1_native as guard

RECEIPT='4b4d80c1d2d08b20cab9aad7153ef57a9efab34d3810f5a7dbc5dbdcf111e5b8'


def checked_zip(path,expected):
    import io
    data=guard.get(path)
    guard.need(sha256(data).hexdigest()==expected,'different archive '+path.name)
    return ZipFile(io.BytesIO(data))


def replay(inputs,returned):
    raw=guard.get(ROOT/'brain'/'rc1_native_receipt.json')
    guard.need(guard.digest(raw)==RECEIPT,'receipt changed')
    facts=json.loads(raw)
    reports=facts['cases']
    guard.need(set(reports)=={'LED','BUS4','NODE6'} and facts['release'] is False,'scope')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/'input').mkdir()
        out=folder/'return'
        with checked_zip(inputs,facts['inputPackageSha256']) as z:
            for name in ['cases.json',*['input/'+row['file'] for row in reports.values()]]:
                (folder/name).write_bytes(z.read('RC1_Native/'+name))
        with checked_zip(returned,facts['returnPackageSha256']) as z:
            guard.need(sorted(i.filename for i in z.infolist() if not i.is_dir())==sorted(facts['files']),'inventory')
            for name,digest in facts['files'].items():
                content=z.read(name)
                guard.need(guard.digest(content)==digest,'changed '+name)
                target=out/name
                target.parent.mkdir(exist_ok=True,parents=True)
                target.write_bytes(content)
        guard.need(guard.run(folder,out,ROOT,False)==0,'native checks')
        import core_tools as c
        import materials99 as mat
        totals=[0,0,0]
        projects=set()
        for key,row in reports.items():
            d=out/key
            notes=(d/'notes.md').read_text('utf-8-sig')
            for result in row['drc']:
                guard.need(result['at'] in notes and result['checked']==126 and result['problems']==0,'DRC note')
            inputfile=folder/'input'/row['file']
            guard.need(guard.digest(guard.get(inputfile))==row['sha256'],'source')
            doc=c.docs(d/'after.epro2')
            pcb=c.bridge.pcb_of(doc)
            counts=row['counts']
            pins=c.pin_map(pcb)
            fills=len(c.items(pcb,'POURED'))
            guard.need(fills==counts['pours'] and len(pins)==counts['pins'],'readback')
            guard.need(len(mat.inspect(doc,key.rstrip('46'))['unbound'])==row['unbound'],'BOM')
            guard.need(any(v.get('value')==row['frame'] for _,v in c.items(c.page(doc),'ATTR')),'frame')
            projects.add(json.loads((d/'pcb.enet').read_bytes())['projectId'])
            totals=[a+b for a,b in zip(totals,[len(c.attrs(pcb)),len(pins),fills])]
            print(key,'reviewed PDF pair 126/0 + 126/0','unbound',row['unbound'])
        guard.need(len(projects)==3 and totals==[57,197,11],'scope totals')
        print('REVIEWED_ARCHIVE_MATCH 3/3 parts=57 pads=197 pours=11 release=false savings=UNKNOWN')
        return facts


if __name__=='__main__':
    sys.addaudithook(guard.offline)
    parser=argparse.ArgumentParser()
    parser.add_argument('inputs',type=Path)
    parser.add_argument('returned',type=Path)
    args=parser.parse_args()
    try:
        replay(args.inputs,args.returned)
    except (ValueError,OSError) as e:
        raise SystemExit('BLOCKED '+str(e))
