"""Regression proof for generated EPRO2. Original evidence stays byte-pinned."""
from pathlib import Path
import hashlib,io,stat,zipfile

# Taken from the three original projects in CostPilot_Joint_Run_Fix.zip.
PINS={
    "V33": {
        "file": "CP_GEN_7A4BFE40467E.epro2",
        "archive": "cacc15afb031086c8f9eafb398f8f47907bc787d64ca21aa21c546fedf1fd9be",
        "members": {
            "project2.json": "aa5aee31370fbbe3e06b7ec40c40ac46072d77a9b16d5a2b426d1aaac98a77c4",
            "CP_GEN_7A4BFE40467E.epru": "7aa89066a3fce70ca23b64f410aea24abbc31ec52d319e53c79540bc9a05aa98"
        }
    },
    "Eight": {
        "file": "CP_GEN_E19B720DB6F3.epro2",
        "archive": "fab59dd4247dfc023c9d24be00c30da0d39db6b758e7b52f5b84b4a51cff0c2d",
        "members": {
            "project2.json": "abc12823e5ad800aa59975b22202b21bfcd8554438aa785c6f201d7525d79872",
            "CP_GEN_E19B720DB6F3.epru": "bd59fb04111da8208c3634085e82cdc6a99afdac1f50c912487c83d9914eb2a7"
        }
    },
    "Nine": {
        "file": "CP_GEN_58A4EA701DF4.epro2",
        "archive": "bc81a0bf7764e5925838c41261db6bb2f43789b680f3f8f34d0006e42b11918b",
        "members": {
            "project2.json": "7a3c883fc5c8013e2825a4bb9f4033cd24696c0226990f232393be9898e70481",
            "CP_GEN_58A4EA701DF4.epru": "c3dfccd5595ad487c305851c9deb5509fec9a7b4861e061663406cf59d866b88"
        }
    }
}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def runtime(here,argv):
    if len(argv)>1:
        raise ValueError('usage: test_routes_active.py [RUNTIME]')
    roots=[Path(argv[0])] if argv else [here/'CostPilot',here.parent.parent]
    for path in roots:
        if (path/'brain/custom_board.py').is_file():
            return path.resolve()
    raise ValueError('找不到工作台。请在已解压的联合包中运行，或传入含 brain 目录的工作台路径。')

def check_project(case,raw,reported,*,original=False):
    pin=PINS[case]
    actual=sha(raw)
    if reported!=actual:
        raise ValueError(case+' reported SHA differs from generated archive '+actual)
    identical=actual==pin['archive']
    if original and not identical:
        raise ValueError(case+' original archive SHA mismatch '+actual)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            entries=z.infolist()
            if len(entries)!=2 or {i.orig_filename for i in entries}!=set(pin['members']):
                raise ValueError(case+' missing, renamed, extra or duplicate entry')
            hosts=[]
            for i in entries:
                if (i.filename!=i.orig_filename or i.flag_bits & 1 or i.compress_type not in (0,8)
                    or i.file_size>2000000 or stat.S_ISLNK(i.external_attr>>16)):
                    raise ValueError(case+' unexpected ZIP entry '+i.filename)
                digest=sha(z.read(i))
                if digest!=pin['members'][i.filename]:
                    raise ValueError(case+' content drift '+i.filename+' actual='+digest+' archive='+actual)
                hosts.append(i.create_system)
    except zipfile.BadZipFile as exc:
        raise ValueError(case+' invalid archive '+actual) from exc
    return dict(case=case,content='MATCH',members=2,byteMatch=identical,actualSHA256=actual,
                referenceSHA256=pin['archive'],createSystem=hosts)
