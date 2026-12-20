from pathlib import Path
import subprocess, sys
case = Path(__file__).resolve().parent
raise SystemExit(subprocess.call([sys.executable, '-X', 'utf8', '-B', str(case.parent/'run.py'), case.name]))
