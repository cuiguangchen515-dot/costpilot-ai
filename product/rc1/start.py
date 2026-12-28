"""CostPilot AI v1.0 RC1. Local application launcher, isolated from site packages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socketserver
import sys
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
HOST = '127.0.0.1'
VERSION = '1.0.0-rc.1'


def verify():
    found = set()
    critical = {'start.py','Start.cmd','README.txt','VERSION.json','brain/OFFLINE_ONLY',
                'brain/BANK30_ONLY','brain/studio.py','brain/serve_studio.py','web/studio.js',
                'web/index.html','web/studio.css','samples/led.epro2','samples/led.json'}
    try:
        for line in (ROOT/'SHA256SUMS').read_text('utf8').splitlines():
            expected, name = line.split('  ',1)
            path = (ROOT/name).resolve()
            if (not re.fullmatch('[0-9a-f]{64}',expected) or name in found or
                    not path.is_relative_to(ROOT) or path.relative_to(ROOT).as_posix()!=name or
                    not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected):
                raise ValueError(name)
            found.add(name)
        meta = json.loads((ROOT/'VERSION.json').read_bytes())
        if not critical.issubset(found) or len(found)!=meta['files'] or meta['version']!=VERSION or \
                meta['release'] is not False or meta['live'] is not False:
            raise ValueError('VERSION.json')
        for folder in ['brain','scripts','web']:
            for path in (ROOT/folder).rglob('*'):
                if path.is_file() and path.relative_to(ROOT).as_posix() not in found and '__pycache__' not in path.parts:
                    raise ValueError(path.name)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        raise SystemExit('校验失败，请在新的空目录重新完整解压。文件或清单异常 '+str(exc)) from None
    print(f'MATCH {len(found)} files | CostPilot AI {VERSION} | offline | release=false',flush=True)


def no_io(event,args):
    if event.startswith(('socket.','subprocess.','os.system','os.startfile','ctypes.dlopen')):
        raise RuntimeError('Self-check must stay offline')


def selfcheck(studio):
    # No listener, shell, browser or model transport during the portable self-check.
    def call(**kwargs):
        v = studio.handle_reopen(json.dumps(kwargs).encode())
        assert v['release'] is False
        return v

    catalog = studio.handle(b'{"op":"catalog"}')
    assert catalog['version']==VERSION and catalog['live'] is False and catalog['bankOnly'] and catalog['release'] is False
    assert b'V1.0 RC1' in (ROOT/'web/studio.js').read_bytes()
    print('PASS offline catalog and UI',flush=True)
    c = dict(op='dialog72', family='CP63', boards=100, before=None)
    def plan(text):
        return call(**c,action='preview',text=text,provider='local',consent=False,prior=None)
    def apply(text):
        d = plan(text)
        assert d['status']=='PREVIEW' and 'project' not in d
        out = call(**c,action='confirm',ticket=d['ticket'])
        assert out['status']=='GENERATED'
        project=out['project']
        assert out['receipt']['sha256']==project['sha256']
        c.update(before=project['archive'],boards=project['quote']['boards'])
        return project

    adc=apply('PA2 改为 ADC 输入 100 套')
    assert adc['variant']=='ADC'
    assert plan('PA2 同时接 ADC 和 LED')['reason']=='PIN_CONFLICT_3'
    led=apply('PA2 改为状态灯')
    assert led['variant']=='LED' and led['sha256']!=adc['sha256']
    for p,net in [(adc,'ADC_IN'),(led,'LED_IO')]:
        for items in (p['geometry']['pads'],p['diagram']['terminals']):
            assert [row[1] for row in items if row[0]=='U1.3']==[net]
    print('PASS CP63 ADC > conflict > LED | schematic + PCB',flush=True)
    source = dict(family='CP63',archive=led['archive'],boards=100)
    result = call(op='parts69',csv=None,**source)['report']
    assert result['options'][0]['amount']==336600 and result['verifiedSavings'] is None
    assert result['boardQuote']=='INCOMPLETE' and result['allowPurchase'] is False
    import base64
    sample = base64.b64encode((ROOT/'samples/led.epro2').read_bytes()).decode()
    saved = (ROOT/'samples/led.json').read_text('utf8')
    def match(count):
        return call(op='compare78',family='CP63',archive=sample,saved=saved,boards=count)
    assert match(100)['selected']=='C23162_C6119883' and match(200)['reason']=='REPORT_COUNT'
    qty=apply('套数改为200套')
    assert qty['archive']==led['archive'] and qty['quote']['boards']==200
    assert call(op='mcu63',action='open',boards=200,archive=qty['archive'])['project']['sha256']==led['sha256']
    print('PASS reference report, quantity rejection, unchanged export and reopen',flush=True)
    print('RC1 SELF-CHECK MATCH | no sockets | native DRC NOT_RUN | release=false',flush=True)


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name,self.server_port = self.server_address


def main():
    if sys.version_info<(3,11) or not __debug__:
        raise SystemExit('Use Python 3.11 or newer without -O.')
    parser = argparse.ArgumentParser(description='CostPilot AI local workbench')
    mode = parser.add_mutually_exclusive_group()
    for key in ['verify','check','no-browser']:
        mode.add_argument('--'+key,action='store_true')
    args = parser.parse_args()
    sys.dont_write_bytecode=True
    os.environ.pop('DEEPSEEK_API_KEY',None)
    os.environ['COSTPILOT_ALLOW_LIVE']='0'
    if args.check or args.verify:
        sys.addaudithook(no_io)
    verify()
    if args.verify:
        return
    sys.path.insert(0,str(ROOT/'brain'))
    import studio
    if studio.enabled():
        raise SystemExit('Offline mode required')
    if args.check:
        return selfcheck(studio)
    from serve_studio import Handler
    with LocalServer((HOST,0),Handler) as server:
        url='http://127.0.0.1:%d/'%server.server_port
        print('浏览器地址 '+url,flush=True)
        print('本机离线运行。关闭前请导出工程和报告，再按 Ctrl+C 退出。',flush=True)
        if os.name=='nt' and not args.no_browser:
            try:
                os.startfile(url)
            except OSError:
                print('请复制上方地址到浏览器。')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=='__main__':
    main()
