"""Reopen the exact Muse downloads using the trusted S89 manifest and KiCad 10."""
import sys, json, tempfile, zipfile, hashlib, subprocess, io
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage89'))
from publish89 import inspect, read, check, sha, UI
from bridge89 import model, extract, parse, kicad, counter

NAMES=('BUS4','BUS6','NODE4','NODE6')


def replay(folder, ref, out):
    out.mkdir(exist_ok=False)
    check(hashlib.sha256((folder/'01_review.txt').read_bytes()).hexdigest() ==
          '237521745692fea68168e67e94509d353484fd0022fbc428ca8b0861d68d3af9','NOTES_HASH')
    log=read(folder/'check.json')
    check(log==dict(status='DOWNLOADS_MATCH_REVIEW_NOTES',issues=[],matches=8,nativeDRC='NOT_RUN',release=False),'LOG')
    table=read(UI/'clean89.json')
    report={}
    for n in NAMES:
        row=table[n]
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp)
            for k in ('native','kicad'):
                p=folder/row[k]['file']
                check(sha(p)==row[k]['sha256'] and p.read_bytes()==(ref/n/p.name).read_bytes(),'HASH')
                with zipfile.ZipFile(p) as z:
                    check(z.testzip() is None,'CRC')
                (work/p.name).write_bytes(p.read_bytes())
            (work/'report.json').write_bytes((ref/n/'report.json').read_bytes())
            actual=inspect(n,work)
            check(json.loads(json.dumps(actual))==row,'DIFF')
            stem='CP84_'+n
            _,files,_,_,d=model(n)
            with zipfile.ZipFile(work/row['kicad']['file']) as z:
                check(sorted(z.namelist())==sorted(files),'ARCHIVE')
                z.extractall(work)
            doc=work/(stem+'.kicad_pcb')
            d['traces']=extract(parse(doc.read_bytes()),d)
            stack=kicad(work,stem,d)
            check(stack==row['stack'] and counter(extract(parse(doc.read_bytes()),d))==counter(d['traces']),'SAVE_DRIFT')
            (out/n).mkdir()
            for k in ('erc','refill','reopen'):
                (out/n/(k+'.json')).write_bytes((work/(k+'.json')).read_bytes())
            report[n]=dict(geometry=read(ref/n/'report.json')['geometry'],nativeDRC='NOT_RUN',erc=0,
                           drc=[0,0],parity=0,unconnected=0,overlapsRemoved=len(row['changes']),
                           duplicateLengthMm=row['redundantMm'])
            print(n,report[n],flush=True)
    result=dict(groups=report,release=False,kicad=subprocess.check_output(['kicad-cli','version'],text=True).strip())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    replay(*map(Path,sys.argv[1:]))
