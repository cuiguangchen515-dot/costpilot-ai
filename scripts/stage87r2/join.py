"""Cross-check the later pair against a pinned R1 export in a temporary directory."""
import json
import sys
import tempfile
import shutil
from pathlib import Path
from finish import inspect_pair, FILES
from current import group, MATCH, check, read, sha


def join(kit, old, followup, returned):
    spec = read(followup/'spec.json')
    root = returned/'ADC6'
    project = old/'ADC6/current.epro2'
    check(sha(project)==spec['archivedProjectSHA'], 'R1_PROJECT_CHANGED')
    result = inspect_pair(root,spec)
    check(result==read(returned/'check.json'), 'R2_REPLAY')
    notes = root/'01_review.txt'
    check(notes.is_file() and notes.read_bytes().strip() and sha(notes)!=sha(followup/'01_review.txt'),'NOTES')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        shutil.copyfile(project,folder/'current.epro2')
        check(sha(folder/'current.epro2')==spec['archivedProjectSHA'],'COPY')
        for name in FILES:
            if name in result['files']:
                shutil.copyfile(root/name, folder/name)
                check(sha(folder/name)==result['files'][name],'COPY')
        report = group(kit,folder,'ADC6',read(kit/'registry.json')['cases']['ADC6'])
    ok = report['decision']==MATCH and not result['issues']
    return dict(content='CROSS_SESSION_CONTENT_MATCH_REVIEW_NOTES' if ok else 'BLOCKED',
                r1ProjectAndR2Files=report, pair=result, notesSHA=sha(notes),
                sameInstantProven=False, historicalGate='BLOCKED', nativeDRC='UNKNOWN', release=False)


if __name__=='__main__':
    summary = join(*map(Path,sys.argv[1:]))
    print(json.dumps(summary,indent=2))
    sys.exit(2 if summary['content']=='BLOCKED' else 0)
