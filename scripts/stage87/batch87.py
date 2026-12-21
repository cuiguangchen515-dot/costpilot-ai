from check87 import *

def batch(base,ret):
    return replay86(base,ret,nameset=CASES,verifier=verify87,stem='CP87_',sheet_check=sheet)
if __name__=='__main__':
    result=batch(Path(__file__).resolve().parents[2],Path(sys.argv[1]))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(0 if all(x['decision']=='FILES_MATCH_PENDING_WEB_EVIDENCE' for x in result['groups'].values()) else 2)
