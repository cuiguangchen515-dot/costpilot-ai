from pathlib import Path
import sys,shutil,zipfile,hashlib,json


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pack(old,html,dest,out):
    src=Path(__file__).resolve().parent
    data=json.loads((src.parents[1]/'frontend/src/stage84/fixtures88.json').read_bytes())['BUS4']
    dest.mkdir(exist_ok=False)
    samples=dest/'fixtures'
    samples.mkdir()
    (samples/'BUS4.xml').write_bytes(data['xml'].encode())
    enet=data['enet']
    (samples/'BUS4_ok.enet').write_bytes(json.dumps(enet,indent=2).encode())
    j1,=[v for v in enet['components'].values() if v['props']['Designator']=='J1']
    if j1['pinInfoMap']['2']['net']!='SDA':
        raise ValueError('SOURCE')
    j1['pinInfoMap']['2']['net']='GND'
    (samples/'BUS4_wrong.enet').write_bytes(json.dumps(enet,indent=2).encode())
    for p in (src/'00_Muse.txt',src/'01_review.txt',src/'collect88.py',old/'check_files.py',old/'SOURCES.txt',html):
        shutil.copyfile(p,dest/p.name)
    files=sorted(p for p in dest.rglob('*') if p.is_file())
    manifest=dest/'SHA256SUMS.txt'
    manifest.write_bytes(''.join(sha(p)+'  '+p.relative_to(dest).as_posix()+'\n' for p in files).encode())
    with zipfile.ZipFile(out,'x') as z:
        for p in [manifest]+files:
            z.writestr(zipfile.ZipInfo(p.relative_to(dest).as_posix(),(2026,12,18,0,0,0)),p.read_bytes(),compress_type=8)
    with zipfile.ZipFile(out) as z:
        if z.testzip() is not None:
            raise ValueError('CRC')
    print(out,len(files)+1,out.stat().st_size,sha(out))


if __name__=='__main__':
    pack(*map(Path,sys.argv[1:]))
