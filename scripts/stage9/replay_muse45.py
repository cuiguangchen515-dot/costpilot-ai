"""Read the two pinned S45 packages. Run only the original download checker, offline."""
import contextlib
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import sys
from tempfile import TemporaryDirectory
import zipfile
import pymupdf
from PIL import Image

SENT = '8b29633c17bf39d66a8c9eb4bf28c674453ec9a41f9f51ae776ee3dc6134c448'
RETURN = '72fe053e506d829cd3263c96b2c4ce4f6832ed70c9a976e09b36d98d1994824f'
PROJECT = 'CP42_TVL_H_G'
CN = timezone(timedelta(hours=8))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, what):
    if not ok:
        raise ValueError(what)


def load(path, expected, prefix=''):
    data = path.read_bytes()
    require(sha(data) == expected, 'wrong ZIP')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())), 'archive')
        files = {}
        for obj in z.infolist():
            if obj.is_dir():
                continue
            n = obj.filename.removeprefix(prefix)
            require(obj.filename.startswith(prefix) and re.fullmatch(r'[a-zA-Z0-9_./-]+',n)
                    and not n.startswith('/') and '..' not in n, 'path')
            files[n] = z.read(obj)
        return files


def read_pdf(data, stem):
    with pymupdf.open(stream=data, filetype='pdf') as doc:
        title = doc.metadata['title'].split(' | ')
        expected = {'closed':'开始页','reopened':PROJECT+'.'+PROJECT}.get(stem, PROJECT)
        require(title == [PROJECT,expected,'嘉立创EDA(专业版) - V4.1.128'], 'project')
        raw = doc.metadata['creationDate'].replace("'",'')
        saved = datetime.strptime(raw,'D:%Y%m%d%H%M%S%z').astimezone(CN)
        text = ''.join(''.join(p.get_text().split()) for p in doc)
    if not stem.startswith('drc'):
        require(PROJECT in text and '开始页' in text, 'tabs')
        return saved, saved
    require(all(x in text for x in ('网络(8)','飞线(0)','全部(0)','DRC检查完成，未发现问题检查项126项')), stem)
    times = re.findall(r'检查时间(\d{4}-\d\d-\d\d\d\d:\d\d:\d\d)', text)
    require(len(times)==1, 'panel time')
    checked = datetime.strptime(times[0],'%Y-%m-%d%H:%M:%S').replace(tzinfo=CN)
    require(checked <= saved, 'time order')
    return checked, saved


def verify(sent_path, return_path):
    sent = load(sent_path, SENT)
    received = load(return_path, RETURN, 'costpilot-s45-return/')
    manifest = sent.pop('SHA256SUMS').decode().splitlines()
    require(sorted(manifest)==sorted(sha(v)+'  '+k for k,v in sent.items()),'manifest')
    log = received['offline-test.txt'].decode('utf-8-sig').splitlines()
    require(log[0]=='MATCH 86 files | release=false' and
            [row.split(' |')[0] for row in log[1:]]==[f'S{i} MATCH' for i in range(40,46)],'offline')
    with TemporaryDirectory() as tmp:
        work, root = Path(tmp)/'sent', Path(tmp)/'return'
        for folder, files in ((work,sent),(root,received)):
            for name,data in files.items():
                if folder==root and not name.endswith(('.epro2','.enet','.json')):
                    continue
                q=folder/name
                q.parent.mkdir(parents=True,exist_ok=True)
                q.write_bytes(data)
        sys.path.insert(0,str(work/'brain'))
        sys.argv = ['check45.py', str(root)]
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            runpy.run_path(str(work/'scripts/stage9/check45.py'),run_name='__main__')
        require('MATCH S45 native structure' in output.getvalue(),'native return')
    report=json.loads(received['S45_'+PROJECT+'.epro2_budget.json'])['report']
    sections={}
    images=[]
    for n,data in received.items():
        if n.startswith('workbench-log'):
            sections.update(re.findall(r'===== (.*?) =====(.*?)(?====== |\Z)',data.decode(),re.S))
        if n.endswith('.png'):
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            images.append(sha(data))
    def expect(label,*parts):
        require(all(x in sections[label] for x in parts),label)
    expect('06-reprice-orig','12.6600 USD')
    expect('07-budget13','超出 0.1500 USD，未生成新版本')
    require('确认改板并重新核价' not in sections['07-budget13'] and
            '收起预览' not in sections['08-budget14-typed'],'stale preview')
    expect('09-budget14-preview','余量 0.8500 USD','-0.5700','确认改板并重新核价')
    for pin,(a,b) in report['pinChanges'].items():
        expect('16-budget14-details','\t'.join((pin,a or '新增',b or '移除')))
    expect('12-reprice-new','12.6600 → 13.1500','电路已变，暂停降本比较')
    expect('13-undo','V2',report['beforeFile'])
    expect('14-redo','V3',report['finalSHA256'])
    expect('18-stock2331','已停止比较')
    expect('22-receipt-mismatch',report['beforeFile'],'未通过核对')
    expect('24-receipt-match',report['finalSHA256'],'回执匹配','13.1500 USD')
    stamps={n:read_pdf(received['native/'+n+'.pdf'],n) for n in ('drc1','closed','reopened','drc_after')}
    first,closed,reopened,after=stamps.values()
    require(first[1]<closed[0]<reopened[0]<after[0],'stale panel')
    totals = [sum(line['subtotal'] for line in group.values()) for group in report['prices']]
    require(totals==[126600,137200,131500] and report['headroom']==8500,'prices')
    return dict(sentSHA256=SENT,returnedSHA256=RETURN,manifest=len(manifest),files=len(received),
                screenshots=len(images),uniqueScreens=len(set(images)),museOffline=log,
                originalChecker=output.getvalue().splitlines(),project=PROJECT,
                nativeSHA256=sha(received['native/after.epro2']),downloadSHA256=report['finalSHA256'],
                beforeSHA256=report['beforeSHA256'],pinChanges=report['pinChanges'],counts=report['counts'],
                brandMainland=report['mainland'],boards=100,componentsUSD=[f'{v/10000:.4f}' for v in totals],
                sameFunctionDeltaUSD='-0.5700',versusOriginalUSD='+0.4900',budgetLeftUSD='0.8500',
                pcbDRC='PASS',checksEach=126,issuesEach=0,airwiresEach=0,
                times={n:t[0].isoformat() for n,t in stamps.items()},
                missing=['native schematic full view','native PCB full view','native schematic check'],
                mechanicalFit='UNVERIFIED',boardQuote='INCOMPLETE',verifiedSavings=None,release=False)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit('python -B replay_muse45.py CostPilot_S45_Muse.zip Muse_return_S45.zip')
    def offline(event,args):
        if event.startswith('socket.'):
            raise RuntimeError('offline')
    sys.addaudithook(offline)
    print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2,ensure_ascii=False))
