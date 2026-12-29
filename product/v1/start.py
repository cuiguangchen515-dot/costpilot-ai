"""Local CostPilot preview. Run with Python 3.11+ and its standard library."""
import hashlib
import http.client
import json
import os
from pathlib import Path
from http.server import ThreadingHTTPServer
import socketserver
import sys
from threading import Thread

ROOT=Path(__file__).resolve().parent
HOST='127.0.0.1'


def verify():
    for line in (ROOT/'SHA256SUMS').read_text('utf8').splitlines():
        expected, name=line.split('  ',1)
        path=(ROOT/name).resolve()
        if (not path.is_relative_to(ROOT) or not path.is_file() or
                hashlib.sha256(path.read_bytes()).hexdigest()!=expected):
            raise SystemExit('校验失败，请重新解压完整文件夹。文件 '+name)
    if not all((ROOT/'brain'/name).is_file() for name in ('OFFLINE_ONLY','BANK30_ONLY')):
        raise SystemExit('缺少离线配置，请重新解压。')


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        # Avoid hostname discovery on a local-only preview.
        socketserver.TCPServer.server_bind(self)
        self.server_name,self.server_port=self.server_address


def test(port):
    base='http://'+HOST+':'+str(port)
    def request(path,body=None,status=200,origin=base):
        c=http.client.HTTPConnection(HOST,port,timeout=35)
        try:
            if body is None:
                c.request('GET',path)
            else:
                c.request('POST',path,json.dumps(body).encode(),
                          {'Content-Type':'application/json','Origin':origin,'X-CostPilot':'s9'})
            res=c.getresponse()
            data=res.read()
            assert res.status==status,(path,res.status)
            if status!=200 or body is None:
                return data
            result=json.loads(data)
            assert result['release'] is False
            return result
        finally:
            c.close()

    for url in ('/','/studio.js','/studio.css'):
        assert request(url)
    request('/brain/studio.py',status=404)
    def post(**kw):
        return request('/api/studio',kw)
    def reopen(**kw):
        return request('/api/studio/reopen',kw)
    request('/api/studio',{'op':'catalog'},403,'http://example.invalid')
    catalog=post(op='catalog')
    assert not catalog['live'] and catalog['bankOnly']
    sample=post(op='mix33',sample='FFL')['project']
    assert sample['file']=='CP42_FFL_F_G.epro2'
    q=reopen(op='review36',archive=sample['archive'],previous=None,count=100,book=None)['quote']
    assert q['current']['scenarioBOM']==129900 and q['current']['sha256']==sample['sha256']
    print('PASS   Offline workbench / CP42 / 100 sets USD 12.9900',flush=True)
    def generate(text,previous=None):
        plan=post(op='mix33',text=text,before=previous,provider='local',consent=False)
        assert plan['status']=='PREVIEW',plan.get('reason')
        out=post(op='mix33',ticket=plan['ticket'])
        assert out['status']=='GENERATED'
        return out['project']
    initial=generate('设计3.3V三路混合板，CH1一级低通，CH2二分压，CH3红灯，10k电阻用富捷')
    assert initial['spec']['lanes']=='FVL'
    assert generate('把CH2改成一级低通',initial['spec'])['spec']['lanes']=='FFL'
    edit=generate('把CH1改成两级低通',sample['spec'])
    assert edit['spec']['lanes']=='TFL' and edit['counts']['nets']==8
    recovered=reopen(op='mix33_import',archive=edit['archive'])['project']
    assert recovered['sha256']==edit['sha256']
    price=reopen(op='review36',archive=edit['archive'],previous=sample['archive'],count=100,book=None)['quote']
    assert price['reason']=='CIRCUIT_CHANGED' and price['referenceDelta'] is None
    assert price['current']['scenarioBOM']==140500 and price['verifiedSavings'] is None
    assert reopen(op='mix33_import',archive='bad')['status']=='BLOCKED'
    print('PASS   Generate / edit / PCB and schematic export / reopen / reprice / reject invalid file')


def main():
    if not __debug__ or sys.version_info<(3,11):
        raise SystemExit('Use Python 3.11+ without -O')
    sys.dont_write_bytecode=True
    os.environ['COSTPILOT_ALLOW_LIVE']='0'
    os.environ.pop('DEEPSEEK_API_KEY',None)
    verify()
    sys.path.insert(0,str(ROOT/'brain'))
    from serve_studio import Handler,enabled
    if enabled():
        raise SystemExit('Offline configuration required')
    with LocalServer((HOST,0),Handler) as server:
        if sys.argv[1:]==['--check']:
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                test(server.server_port)
            finally:
                server.shutdown()
                worker.join()
            return
        url='http://127.0.0.1:%d/'%server.server_port
        print('CostPilot AI   V1.0 预览版   本机离线运行',flush=True)
        print('请在浏览器打开 '+url,flush=True)
        print('退出前请导出工程，再在此窗口按 Ctrl+C 停止。',flush=True)
        if os.name=='nt' and len(sys.argv)==1:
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
