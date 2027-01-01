"""One-command rehearsal from a clean checkout. Does not open the editor or send customer data."""
from pathlib import Path
import os,subprocess,sys,tempfile,zipfile,shutil
repo=Path(__file__).resolve().parents[2]
base=repo/'product/intake'
os.chdir(repo)
env=dict(os.environ,COSTPILOT_ALLOW_LIVE='0',DEEPSEEK_API_KEY='',PYTHONUTF8='1')
for key in ('LCSC_MCP_TOKEN','OPENAI_API_KEY','GITHUB_TOKEN'):env.pop(key,None)
def run(*args):subprocess.run(list(map(str,args)),env=env,check=True)
def py(*args):run(sys.executable,'-I','-S','-B','-X','utf8',*args)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp)
        if not (repo/'frontend/node_modules/typescript/bin/tsc').exists():
            run(shutil.which('npm') or 'npm','ci','--prefix','frontend','--no-audit','--no-fund')
        if not (repo/'brain/pdf_reader.zip').exists():
            run(sys.executable,'-I','-m','pip','install','--disable-pip-version-check','--no-deps','--target',t/'site','pypdf==6.21.4')
        run('node','frontend/node_modules/typescript/bin/tsc','-p','frontend','--noEmit')
        run('node','frontend/build-studio.cjs')
        py(base/'build.py',t,t/'site')
        archive=t/'CostPilot_Delivery_Windows.zip'
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:raise RuntimeError('archive CRC')
            z.extractall(t)
        root=t/'CostPilot'
        py(base/'release_preview.py',root,t/'dist')
        wheel=next((t/'dist').glob('*.whl'))
        run(sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','install','--no-index',
            '--no-deps','--no-compile','--target',t/'wheel-install',wheel)
        py(t/'wheel-install/costpilot_ai/__main__.py','--verify')
        py(root/'start.py','--check')
        py(base/'test_aht20.py',root)
        py(base/'test_field.py')
        py(base/'test_part_review.py',root)
        py(base/'test_modules.py',root,t/'module-results','--only','offline')
        # External quote tools use blank fixtures only. Never copy customer originals to CI.
        for folder in ('RFQ','RFQ_RC'):
            shutil.copytree(base/'closeout'/folder,t/folder)
            (t/folder/'proof').mkdir()
        for name in ('quote_desk','test_quote_desk','test_rc_quote','procurement','part_review','test_procurement'):
            shutil.copyfile(base/(name+'.py'),t/(name+'.py'))
        py(t/'test_quote_desk.py')
        py(t/'test_rc_quote.py')
        shutil.copyfile(base/'sourcing_catalog.csv',t/'sourcing_catalog.csv')
        py(t/'test_procurement.py')
        py(base/'review_flow.py',t/'flow.zip')
        for suite in ['custom','stock','delivery','intake','plan','sheet','pcb','install']:
            py(base/('test_'+suite+'.py'),archive if suite=='install' else root)
        for suite in ['custom','delivery','plan','sheet','pcb']:
            fixture=t/(suite+'.json')
            py(base/(suite+'_ui_fixture.py'),root,fixture)
            run('node','--permission','--allow-fs-read='+str(repo),'--allow-fs-read='+str(t),
                '-r',base/'offline.cjs',base/(suite+'_ui.cjs'),fixture)
        print('CostPilot offline checks MATCH | native editor not run | release=false')
