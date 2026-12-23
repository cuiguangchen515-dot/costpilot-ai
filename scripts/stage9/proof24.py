"""Check a quotation against its external source and optional local evidence files."""
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from record21 import verify,strict,need,c
from reentry22 import reenter,LIMIT
from replay_muse12 import same_design


def linked(row, paths):
    expected=set(row['evidence']['linked'])
    if not paths:
        return 'NOT_CHECKED' if expected else 'NO_FILES'
    need(len(paths)<=64 and all(p.is_file() and 0<p.stat().st_size<=16000000 for p in paths)
         and sum(p.stat().st_size for p in paths)<=64000000,'PROOF_SIZE')
    found={'sha256:'+hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    need(found==expected,'PROOF_FILE_MISMATCH')
    return 'DIGEST_MATCH_CONTENT_UNVERIFIED'


def check(path,src,proofs):
    need(src.stat().st_size<=LIMIT and path.stat().st_size<=3000000,'LIMIT')
    r=strict(path.read_bytes())
    need(r['format']=='CP24_RECORD' and 'pair' in r and r.get('origin'),'NEED_PAIRED_IMPORT')
    need(r['origin']['sha256']==c.bridge.sha(src),'WRONG_ORIGINAL')
    need(r['source']==r['project']['sha256'],'SOURCE')
    projects=verify(path)
    with TemporaryDirectory() as td:
        root=Path(td)
        original=reenter(src.read_bytes(),root,'verify')
        need(original['origin']==r['origin'],'PROVENANCE')
        current,base=[root/name for name,_ in projects]
        for name,raw in projects:
            with (root/name).open('xb') as f:
                f.write(raw)
        need(same_design(base,root/original['file']),'ORIGINAL_MISMATCH')
        with TemporaryDirectory() as new:
            result=reenter(current.read_bytes(),new,'verify2')
            need(result['origin']['profile']==original['origin']['profile'],'TEMPLATE')
        x,y=[c.bridge.pcb_of(c.docs(p)) for p in (base,current)]
        copper=lambda pcb:[r for r in pcb if r[0] not in ('META','ATTR')]
        need(copper(x)==copper(y) and c.pin_map(x)==c.pin_map(y),'PCB_DRIFT')
    print('MATCH original, V0, V1 design and quotation |',r['response']['status'],
          '| proofs',linked(r,proofs),'| verifiedSavingsCNY=null release=false')


if __name__=='__main__':
    check(Path(sys.argv[1]),Path(sys.argv[2]),[Path(p) for p in sys.argv[3:]])
