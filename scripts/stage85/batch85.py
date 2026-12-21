"""Summarize evidence without editing any project or prior log."""
from gate import *
def batch(base,folder):
    groups={};ids={}
    for name in CASES:
        f=folder/name
        if not f.is_dir() or not any(f.iterdir()):
            groups[name]=dict(decision='NO_EVIDENCE');continue
        result=evaluate(base,name,f)
        groups[name]=result
        ident=result.get('projectHash')
        if ident:ids.setdefault(ident,[]).append(name)
    for cases in ids.values():
        if len(cases)>1:
            for name in cases:
                groups[name]['issues'].append('DUPLICATE_PROJECT_ID')
                groups[name]['decision']='BLOCKED'
    return dict(groups=groups,release=False,nativeDRC='SEE_OPERATOR_RECORDS')
if __name__=='__main__':
    data=batch(Path(__file__).resolve().parents[2],Path(sys.argv[1]))
    print(json.dumps(data,ensure_ascii=False,indent=2))
    sys.exit(0 if all(x['decision']=='FILES_MATCH_PENDING_WEB_EVIDENCE' for x in data['groups'].values()) else 2)
