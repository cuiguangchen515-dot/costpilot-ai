"""Local repository evidence only. No network, registration or eligibility assertion."""
from pathlib import Path
import json,subprocess,sys

ROOT=Path(__file__).resolve().parents[2]

def check():
    def text(p):return (ROOT/p).read_text('utf-8')
    if '#嘉立创EDA AI生态热身赛' not in text('README.md').splitlines():raise ValueError('TOPIC')
    if 'MIT License' not in text('LICENSE') or 'release=false' not in text('docs/acceptance.md'):
        raise ValueError('DOCS')
    subprocess.run([sys.executable,'-B','tools/check_timeline.py'],cwd=ROOT,check=True)
    examples=sorted(x.parent for x in (ROOT/'examples').glob('*/input.json'))
    if len(examples)<3:raise ValueError('EXAMPLE_COUNT')
    for p in examples:
        md=text(p/'README.md')
        if not all(x in md for x in ['安装','预期','run.py']):raise ValueError('EXAMPLE_DOC')
        subprocess.run([sys.executable,'-B','-X','utf8',str(p/'run.py')],cwd=ROOT,check=True)
    print(json.dumps(dict(localExamples=len(examples),topic=True,license='MIT',
                          acceptance='PRESENT',timeline='INDEX_ONLY',registration='UNKNOWN',
                          video='NOT_VERIFIED',eligibility='UNCONFIRMED',release=False)))
if __name__=='__main__':check()
