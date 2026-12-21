"""Build a single native-only kit from byte-verified S89 downloads."""
from pathlib import Path
import sys, json, zipfile, shutil
from web810 import NAMES, sha, check, read, baseline, fingerprint

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'stage89'))
from bridge89 import model, parse, extract, UI


def pack(ret,prior,history,out,archive):
    out.mkdir(exist_ok=False)
    (out/'projects').mkdir()
    catalog=read(UI/'clean89.json')
    known=set(read(history/'Muse_S87/registry.json')['oldProjects'])
    for p in history.rglob('schematic.enet'):
        known.add(fingerprint(p))
    cfg=dict(cases={},oldProjects=sorted(known),release=False)
    for n in NAMES:
        record=catalog[n]
        _,_,_,bindings,d=model(n)
        kicad=ret/record['kicad']['file']
        src=ret/record['native']['file']
        check(sha(src)==record['native']['sha256'] and sha(kicad)==record['kicad']['sha256'],'NOT_S89')
        with zipfile.ZipFile(kicad) as z:
            d['traces']=extract(parse(z.read('CP84_'+n+'.kicad_pcb')),d)
        check(json.loads(json.dumps(d['traces']))==record['traces'],'TRACES')
        proof=out/'proof'/n/'routes.json'
        proof.parent.mkdir(parents=True)
        proof.write_bytes((json.dumps(d,separators=(',',':'))+'\n').encode())
        shutil.copyfile(src,out/'projects'/src.name)
        g=read(prior/'clean'/n/'report.json')['geometry']
        cfg['cases'][n]=dict(file=src.name,sha=sha(src),plan=sha(proof),bindings=bindings,geometry=g)
    (out/'registry.json').write_bytes(json.dumps(cfg,indent=2).encode())
    for n in NAMES:
        baseline(out,n)
    for folder,scripts in [('stage4','extract'),('stage56','verify'),('stage7','audit7 native web72 web73'),
        ('stage82','bridge'),('stage83','followup'),('stage84','audit84 web84'),('stage85','gate'),
        ('stage86','native86 batch86'),('stage87','check87'),('stage87r1','current'),('stage87r2','review'),
        ('stage810','web810')]:
        dest=out/'scripts'/folder
        dest.mkdir(parents=True)
        for k in scripts.split():
            shutil.copyfile(HERE.parent/folder/(k+'.py'),dest/(k+'.py'))
    for p in (prior/'SOURCES.txt',prior/'check_files.py',HERE/'00_Muse.txt',HERE/'01_review.txt'):
        shutil.copyfile(p,out/p.name)
    files=sorted(p for p in out.rglob('*') if p.is_file())
    manifest=out/'SHA256SUMS.txt'
    manifest.write_bytes(''.join(sha(p)+'  '+p.relative_to(out).as_posix()+'\n' for p in files).encode())
    with zipfile.ZipFile(archive,'x') as z:
        for f in [manifest]+files:
            z.writestr(zipfile.ZipInfo(f.relative_to(out).as_posix(),(2026,12,18,0,0,0)),f.read_bytes(),compress_type=8)
    with zipfile.ZipFile(archive) as z:
        check(z.testzip() is None,'CRC')
    print(archive,len(files)+1,archive.stat().st_size,sha(archive))


if __name__=='__main__':
    pack(*map(Path,sys.argv[1:]))
