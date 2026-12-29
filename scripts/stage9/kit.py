"""Copied to the portable package root as run.py. No remote output or uploads."""
import hashlib,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def verify():
    lines=(ROOT/'SHA256SUMS.txt').read_text('utf-8').splitlines()
    names=set()
    for row in lines:
        hexdigest,n=row.split('  ',1)
        p=ROOT/n
        if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=hexdigest:
            raise SystemExit('BLOCKED digest '+n)
        names.add(n)
    actual={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file() and
            p.relative_to(ROOT).parts[0] not in ('results','.git') and not p.name.startswith(('Return_S99_BUS6_','Return_S99_R42_BUS6_')) and p.name!='SHA256SUMS.txt' and '__pycache__' not in p.parts}
    if actual!=names:raise SystemExit('BLOCKED unexpected package file. Keep all outputs in results/.')
    print('MATCH',len(lines),'release=false',flush=True)

def execute(*args,cwd=ROOT):
    rc=subprocess.call([sys.executable,'-X','utf8','-B',*args],cwd=cwd)
    if rc:raise SystemExit(rc)

if __name__=='__main__':
    os.chdir(ROOT)
    verify()
    cmd=sys.argv[1:] or ['serve']
    # This acceptance package uses only local edits.
    for k in ('DEEPSEEK_API_KEY','DEEPSEEK_MODEL','COSTPILOT_ALLOW_LIVE','COSTPILOT_TUNNEL_PORT'):
        os.environ.pop(k,None)
    os.environ.pop('COSTPILOT_PRICE_BOOK',None)
    if cmd==['verify']:sys.exit(0)
    if cmd[0]=='s27':
        execute('scripts/stage9/accept27.py',*cmd[1:])
    elif cmd==['split26']:
        subprocess.run(['node','scripts/stage9/test26.mjs','samples27','results/split26'],check=True)
    elif cmd[0]=='s24':
        execute('scripts/stage9/accept24.py',*cmd[1:])
    elif cmd==['quotes24']:
        subprocess.run(['node','scripts/stage9/test24.mjs','samples24','results/quotes24'],check=True)
    elif cmd[0]=='proof24' and len(cmd)>=3:
        execute('scripts/stage9/proof24.py',*cmd[1:])
    elif cmd[0]=='s21':
        execute('scripts/stage9/accept21.py',*cmd[1:])
    elif cmd[0]=='record' and len(cmd)==2:
        execute('scripts/stage9/record21.py',cmd[1])
    elif cmd==['quotes21']:
        subprocess.run(['node','scripts/stage9/test_receipt21.mjs','samples21','results/quotes21'],check=True)
    elif cmd[0]=='s18':
        execute('scripts/stage9/accept18.py',*cmd[1:])
    elif cmd[0]=='s15':
        execute('scripts/stage9/accept15.py',*cmd[1:])
    elif cmd==['samples15']:
        execute('scripts/stage9/verify15.py')
    elif cmd==['combined']:
        execute('scripts/stage9/combined12.py')
    elif cmd==['samples']:
        execute('scripts/stage9/review12.py')
    elif cmd[0]=='paired':
        execute('brain/compare12.py',*cmd[1:])
    elif cmd==['regression12']:
        execute('-m','unittest','discover','-s','tests','-p','test_combined12.py',cwd=ROOT/'brain')
    elif cmd==['closeout']:
        execute('scripts/stage9/closeout.py')
    elif cmd[0]=='audit99':
        execute('brain/native99.py',*cmd[1:])
    elif cmd[0]=='offers':
        execute('brain/rc_offers.py',*cmd[1:])
    elif cmd==['offline']:
        execute('-m','unittest','discover','-s','tests',cwd=ROOT/'brain')
        print('OFFLINE_TESTS_OK release=false')
    elif cmd in (['c51'],['c5'],['c5-native']):
        execute('scripts/stage9/flow99.py',cmd[0])
    elif cmd==['c3a-native']:
        execute('scripts/stage9/flow99.py','c3a-native')
    elif cmd==['flow']:
        execute('scripts/stage9/flow99.py')
    elif cmd==['flow-native']:
        execute('scripts/stage9/flow99.py','native')
    elif cmd==['desktop']:
        execute('brain/desktop_cases.py','results/desktop')
    elif len(cmd)==3 and cmd[:2]==['serve','--price-book']:
        book=Path(cmd[2]).resolve()
        if book.is_relative_to(ROOT) or not book.is_file():
            raise SystemExit('Use an external local price book outside this package.')
        os.environ['COSTPILOT_PRICE_BOOK']=str(book)
        execute('brain/serve_studio.py')
    elif cmd==['serve']:
        execute('brain/serve_studio.py')
    elif cmd==['browser']:
        execute('scripts/stage9/browser.py','--out','results/mock')
    elif cmd==['review']:
        execute('scripts/stage9/review.py','results/mock')
    elif cmd==['edit-browser']:
        execute('scripts/stage9/edit_browser.py','--out','results/edit')
    elif cmd==['edit-review']:
        execute('scripts/stage9/edit_review.py','results/edit')
    elif cmd in (['native','BUS4'],['native','BUS6']):
        execute('scripts/stage9/layout_review.py','results',cmd[1])
    elif cmd==['catalog']:
        execute('scripts/stage9/layout_review.py','results','catalog')
    elif cmd==['smoke']:
        from http.server import ThreadingHTTPServer
        from threading import Thread
        sys.path.insert(0,str(ROOT/'brain'))
        from serve_studio import Handler
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            url='http://127.0.0.1:'+str(server.server_port)
            Thread(target=server.serve_forever,daemon=True).start()
            try:
                execute('scripts/stage9/browser.py','--url',url,'--out','results/mock')
                execute('scripts/stage9/layout_review.py','results','prepare')
                execute('scripts/stage9/edit_browser.py','--url',url,'--out','results/edit')
                execute('scripts/stage9/edit_review.py','results/edit')
            finally:
                server.shutdown()
    else:raise SystemExit('verify | s27 [verify or adc4 node4 adc6 node6] | split26 | s24 [verify or adc4 node4 adc6 node6] | quotes24 | proof24 RECORD ORIGINAL [PROOFS...] | s21 [verify or adc4 node6 adc6 node4] | quotes21 | record FILE | s18 [verify or adc4 node6 adc6 node4] | s15 [rc bus node adc] | samples15 | samples | combined | regression12 | paired | closeout | c51 | c5 | c5-native | c3a-native | offers | flow | flow-native | audit99 | offline | catalog | desktop | smoke | serve | browser | review | edit-browser | edit-review | native BUS4 | native BUS6')
