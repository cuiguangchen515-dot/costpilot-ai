"""Build a separate customer intake preview, leaving the S81 candidate frozen."""
from pathlib import Path
import sys, zipfile, json, hashlib, io, re

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
RC=ROOT/'product/rc1'
DOWNLOAD='CostPilot_Delivery_Windows.zip'
VERSION='1.6.0-preview.4+review.4'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def windows(text):
    return text.replace('\r\n','\n').replace('\n','\r\n').encode()


def assets(site):
    vendor=ROOT/'brain/pdf_reader.zip'
    if not vendor.exists():
        with zipfile.ZipFile(vendor,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for ext in ('*.py','*.json'):
                for path in sorted((site/'pypdf').rglob(ext)):
                    z.write(path,path.relative_to(site).as_posix())
            z.write(site/'pypdf-6.21.4.dist-info/licenses/LICENSE','LICENSE')
    with zipfile.ZipFile(vendor) as z:
        assert z.testzip() is None and 'pypdf/__init__.py' in z.namelist()
        assert '6.21.4' in z.read('pypdf/_version.py').decode()
        return {'brain/pdf_reader.zip':vendor.read_bytes(),'PDF-LICENSE.txt':z.read('LICENSE')}


def launch():
    text=(RC/'start.py').read_text('utf8')
    text=text.replace("VERSION = '1.0.0-rc.1'","VERSION = '"+VERSION+"'")
    text=text.replace("'brain/OFFLINE_ONLY',","'brain/aht20_model.py','brain/module_bench.py','brain/part_candidates.py','brain/board_quality.py','brain/custom_board.py','brain/stock_quote.py','brain/delivery.py','brain/review_gerber.py','brain/pcb_router.py','brain/pcb_design.py','brain/sheet_packages.py','brain/sheet_logic.py','brain/sheet_native.py','brain/planning.py','brain/intake.py','brain/intake_rules.py','brain/intake_files.py','brain/pdf_reader.zip','brain/intake_ocr.ps1',")
    text=text.replace("catalog['version']==VERSION","catalog['version']=='1.0.0-rc.1'")
    text=text.replace("    args = parser.parse_args()","    parser.add_argument('--intake-ai',action='store_true')\n    args = parser.parse_args()")
    text=text.replace("    os.environ.pop('DEEPSEEK_API_KEY',None)","    if not args.intake_ai or args.check or args.verify:\n        os.environ.pop('DEEPSEEK_API_KEY',None)")
    text=text.replace("    from serve_studio import Handler", """    import intake
    if args.intake_ai:
        import getpass
        from providers import settings
        if not os.environ.get('DEEPSEEK_MODEL'):
            os.environ['DEEPSEEK_MODEL']=input('DeepSeek model ID: ').strip()
        if not os.environ.get('DEEPSEEK_API_KEY'):
            os.environ['DEEPSEEK_API_KEY']=getpass.getpass('DeepSeek API key (hidden): ').strip()
        try:settings()
        except Exception:raise SystemExit('模型或密钥格式无效。可用 Start.cmd 离线启动。')
        intake.AI_ENABLED=True
        print('DeepSeek 仅在项目资料页明确授权后发送摘录。',flush=True)
    from serve_studio import Handler""")
    text=text.replace("本机离线运行。","仅监听本机。").replace(" | offline |"," | local |")
    text=text.replace("    print('RC1 SELF-CHECK MATCH", """    import intake
    project=dict(name='需求验证',note='设计数据采集板，主控 ESP32-S3，输入 5V，I2C，板框 50x40 mm，100 套',docs=[],answers={},ack=True)
    assert intake.confirm(project)['normalized']['quantity']==100
    project['note']+='。输入 12V'
    assert 'input' in intake.review(project)['questions']
    import planning
    for f in (ROOT/'demos').glob('*.design.json'):
        result=planning.run(dict(design=json.loads(f.read_bytes())))['plan']
        assert len(result['alternatives'])==3 and not result['release']
        assert result['quoteStatus']=='INCOMPLETE'
    assert len(list((ROOT/'demos').glob('*.design.json')))==2
    from sheet_native import run as draft
    sample=planning.run(dict(design=json.loads((ROOT/'demos/greenhouse.design.json').read_bytes())))['plan']
    data=draft({'saved':sample})
    assert draft({'saved':sample,'archive':data['archive']})['checked']['pins']==73
    from pcb_design import run as pcb
    board=pcb({'saved':sample})['board']
    assert board['unconnected']==0 and len(board['pads'])==118 and not board['release']
    from delivery import run as deliver
    result=deliver({'saved':sample})
    assert result['report']['local']['pads']==118 and len(result['report']['gerber'])==7
    assert not result['report']['approvedForFabrication']
    import custom_board as cb
    custom=cb.run(dict(action='build',spec={k:v for k,v in cb.EXAMPLES[0].items() if k!='title'}))
    assert len(custom['board']['pads'])==8 and custom['board']['unconnected']==0
    print('NETLIST SELF-CHECK MATCH | 32 x 22 | native DRC NOT_RUN',flush=True)
    print('DELIVERY SELF-CHECK MATCH | 7 review layers | release=false',flush=True)
    print('PCB SELF-CHECK MATCH | 118 pads | native DRC NOT_RUN',flush=True)
    print('SCHEMATIC SELF-CHECK MATCH | draft only | release=false',flush=True)
    print('PLANNER SELF-CHECK MATCH | two inputs, three tiers, release=false',flush=True)
    print('INTAKE SELF-CHECK MATCH | conflict blocked | release=false',flush=True)
    print('RC1 SELF-CHECK MATCH""")
    return text.encode()


def build(out,site):
    files=assets(site)
    for row in (RC/'installed-SHA256SUMS').read_text().splitlines():
        pin,name=row.split('  ',1)
        if name in ('Start.cmd','start.py','README.txt','VERSION.json','brain/OFFLINE_ONLY'):
            continue
        path=RC/'inputs'/name
        data=(path if path.exists() else ROOT/name).read_bytes()
        if not name.startswith('web/') and name!='brain/serve_studio.py':
            assert sha(data)==pin,name
        files[name]=data
    for f in ('aht20_model.py','module_bench.py','part_candidates.py','board_quality.py','custom_board.py','stock_quote.py','delivery.py','review_gerber.py','pcb_router.py','pcb_design.py','sheet_packages.py','sheet_logic.py','sheet_native.py','planning.py','intake.py','intake_files.py','intake_rules.py','intake_ocr.ps1'):
        files['brain/'+f]=(ROOT/'brain'/f).read_bytes()
    files['start.py']=launch()
    for path,content in files.items():
        if path.endswith('.py'):
            compile(content,path,'exec')
    cmd=(RC/'Start.cmd').read_text('utf8')
    files['Start.cmd']=windows(cmd)
    files['Start_AI.cmd']=windows(cmd.replace('set "DEEPSEEK_API_KEY="','').replace('start.py %*','start.py --intake-ai %*'))
    files['README.txt']=b'\xef\xbb\xbf'+windows((BASE/'NETLIST.md').read_text('utf8')+'\n\n'+(BASE/'DELIVERY.md').read_text('utf8')+'\n\n'+(BASE/'PCB.md').read_text('utf8')+'\n'+'\n\n'+(BASE/'SCHEMATIC.md').read_text('utf8')+'\n\n'+(BASE/'PLANNER.md').read_text('utf8')+'\n\n'+(BASE/'USER.md').read_text('utf8'))
    for item in sorted((BASE/'examples').iterdir()):
        if item.is_file():
            files['examples/'+item.name]=item.read_bytes()
    for item in sorted((BASE/'replay').glob('*')):
        files['replay/'+item.name]=item.read_bytes()
    for item in sorted((BASE/'demos').glob('*.design.json')):
        files['demos/'+item.name]=item.read_bytes()
    assert b'pl-matrix' in files['web/studio.css'] and b'pl-matrix' in files['web/studio.js']
    files['water/01_水质需求.md']=(BASE/'water/01_水质需求.md').read_bytes()
    files['VERSION.json']=json.dumps(dict(version=VERSION,base='1.0.0-rc.1',release=False,live=False,
        optionalIntakeAI='DeepSeek, explicit startup and per-request approval',files=len(files)+1),indent=2).encode()
    assert b'/api/intake' in files['web/studio.js'] and b'ci-drop' in files['web/studio.css']
    files['SHA256SUMS']=''.join(sha(b)+'  '+name+'\n' for name,b in sorted(files.items())).encode()
    out.mkdir(parents=True,exist_ok=True)
    target=out/DOWNLOAD
    with zipfile.ZipFile(target,'x') as z:
        for name,data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo('CostPilot/'+name,(2026,12,29,0,0,0)),data,zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        assert all(z.read('CostPilot/'+k)==v for k,v in files.items())
    print(target.name,len(files),target.stat().st_size,sha(target.read_bytes()))


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('build.py OUTPUT_DIRECTORY PYPDF_SITE_PACKAGES')
    build(Path(sys.argv[1]),Path(sys.argv[2]))
