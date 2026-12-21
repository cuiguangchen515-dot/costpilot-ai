"""Collect offline UI downloads from an explicit allowlist."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def collect(root):
    src=root/'return89'
    target=root/'Muse_return_S89.zip'
    if src.is_symlink() or not src.is_dir() or target.exists():
        raise ValueError('Use a new return89 folder without existing archive')
    want=json.loads((root/'expected.json').read_bytes())
    if len(want)!=8 or any(Path(k).name!=k or not k.startswith('CP89_') for k in want):
        raise ValueError('Unexpected manifest')
    files={}
    issues=[]
    for filename in ['01_review.txt',*sorted(want)]:
        path=src/filename
        if path.is_symlink() or not path.is_file() or path.stat().st_size>3_000_000:
            issues.append('MISSING_OR_SIZE '+filename)
            continue
        data=path.read_bytes()
        files[filename]=data
        if filename in want:
            if sha(data)!=want[filename]:
                issues.append('HASH '+filename)
        elif not data.strip() or data==(root/'01_review.txt').read_bytes():
            issues.append('NOTES_INCOMPLETE')
    report={'status':'BLOCKED' if issues else 'DOWNLOADS_MATCH_REVIEW_NOTES','issues':issues,
            'matches':sum(sha(files[k])==v for k,v in want.items() if k in files),
            'nativeDRC':'NOT_RUN','release':False}
    files['check.json']=(json.dumps(report,indent=2)+'\n').encode()
    with zipfile.ZipFile(target,'x',8) as z:
        for name,data in files.items():
            z.writestr('return89/'+name,data)
    with zipfile.ZipFile(target) as z:
        if z.testzip() or len(z.namelist())!=len(files) or any(z.read('return89/'+k)!=v for k,v in files.items()):
            raise ValueError('ZIP_INTEGRITY')
    print(report)
    print(target.name,len(files),'files',target.stat().st_size,'bytes',sha(target.read_bytes()))
    return 2 if issues else 0


if __name__=='__main__':
    sys.exit(collect(Path(__file__).resolve().parent))
