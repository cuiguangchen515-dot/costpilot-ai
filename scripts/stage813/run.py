import sys
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base/'scripts/stage813'))
from direct813 import main
if __name__=='__main__':
    try:
        sys.exit(main(base,sys.argv[1] if len(sys.argv)==2 else ''))
    except Exception as e:
        print('STOP',type(e).__name__,str(e)[:200])
        sys.exit(1)
