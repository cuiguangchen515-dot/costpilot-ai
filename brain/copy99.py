"""Build the disposable BUS6 repour case with separate board and document IDs."""
import hashlib
import zipfile
from pathlib import Path
import core_tools as core
from native99 import ROOT, need, reference, signature, rows, project

NAME = 'CP99_R4_BUS6'
KINDS = ('BOARD','SCH','SCH_PAGE','PCB')


def members(path):
    """For trusted locally generated test copies. Keep the live archive pin separate."""
    with zipfile.ZipFile(path) as archive:
        names=archive.namelist()
        need(len(set(names))==len(names),'DUPLICATE_MEMBER')
        return sorted((info.filename,archive.read(info)) for info in archive.infolist())


def uid(kind):
    return hashlib.sha256((NAME+'-'+kind).encode()).hexdigest()[:16]


def make(target):
    source=ROOT/'refs99'/'CP98_BUS6.epro2'
    original=reference('BUS6')
    need(not rows(original,'POURED') and len(rows(original,'POUR'))==5,'SOURCE_PROFILE')
    docs=core.docs(source)
    mapping={old:uid(kind) for kind,old in docs if kind in KINDS}
    need(len(mapping)==4 and not set(mapping).intersection(mapping.values()),'IDS')
    out={}
    for (kind,old),records in docs.items():
        if kind in KINDS:
            _,info=core.items(records,'META')[0]
            info['title']=NAME
            for k in ('schematic','board'):
                if k in info:
                    info[k]=mapping[info[k]]
        out[kind,mapping.get(old,old)]=records
    dest=Path(target)/(NAME+'.epro2')
    need(not dest.exists(),'EXISTS')
    core.bridge.encode(source,out,dest)
    check=core.docs(dest)
    page=check['PCB',uid('PCB')]
    need(signature(original)==signature(page) and project(original)==project(page),'PCB_DIFF')
    need(not any(old in str(check) for old in mapping),'DANGLING_DOC_ID')
    return dest


if __name__=='__main__':
    p=make(ROOT/'refs99')
    print(uid('PCB'),hashlib.sha256(p.read_bytes()).hexdigest())
