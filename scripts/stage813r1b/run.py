from pathlib import Path
import sys
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'scripts/stage813r1b'))
from continuation import main
if __name__=='__main__':
    try:sys.exit(main(base,sys.argv[1] if len(sys.argv)==2 else ''))
    except Exception as exc:
        print('STOP',type(exc).__name__,str(exc)[:160])
        sys.exit(1)
