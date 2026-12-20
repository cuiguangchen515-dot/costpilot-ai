import sys
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'scripts/stage814'))
from direct814 import main
if __name__=='__main__':
    try:
        sys.exit(main(base,sys.argv[1:]))
    except Exception as exc:
        print('STOP',type(exc).__name__,str(exc)[:180])
        sys.exit(1)
