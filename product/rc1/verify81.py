"""Validate the distributed RC1 bytes. Does not launch a browser or open any socket."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import zipfile

BASE=Path(__file__).resolve().parent
NAME='CostPilot_AI_v1.0_RC1_Windows.zip'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def verify(root, export_dir=None, native=None):
    if not __debug__ or sys.version_info<(3,11):
        raise SystemExit('Use Python 3.11+ without -O')
    root=root.resolve()
    os.environ.pop('DEEPSEEK_API_KEY',None)
    os.environ['COSTPILOT_ALLOW_LIVE']='0'
    def offline(event,args):
        if event.startswith(('socket.','subprocess.','os.system','os.startfile','ctypes.dlopen')):
            raise RuntimeError('offline only')
    sys.addaudithook(offline)
    expected=(BASE/'candidate.sha256').read_text('ascii').split()[0]
    archive=BASE/NAME
    assert sha(archive.read_bytes())==expected, 'WRONG_CANDIDATE'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for item in z.namelist():
            assert item.startswith('CostPilot/')
            f=(root/item[len('CostPilot/'):]).resolve()
            assert f.is_relative_to(root) and f.read_bytes()==z.read(item),item
        print('CANDIDATE MATCH',expected,len(z.namelist()),'files including manifest',flush=True)
    sys.path[:0]=[str(root),str(root/'brain'),str(BASE/'scripts/stage9')]
    import start
    start.verify()
    import studio
    from serve_studio import Handler,WEB
    assert WEB.resolve()==root/'web' and Path(studio.__file__).resolve()==root/'brain/studio.py'
    assert not studio.enabled()
    def call(path,payload=None,origin='http://127.0.0.1:8791',status=200):
        h=object.__new__(Handler)
        h.request_version='HTTP/1.1'
        h.requestline=path
        h.path=path
        h.command='GET' if payload is None else 'POST'
        h.headers={'Origin':origin,'Host':'127.0.0.1:8791','X-CostPilot':'s9',
                   'Content-Type':'application/json','Content-Length':str(len(payload or b''))}
        h.rfile=BytesIO(payload or b'')
        h.wfile=BytesIO()
        if payload is None:
            h.do_GET()
        else:
            h.do_POST()
        header,_,data=h.wfile.getvalue().partition(b'\r\n\r\n')
        assert int(header.split()[1])==status and b'Cache-Control: no-store' in header
        return data
    for url in ('/','/studio.css','/studio.js'):
        assert call(url)==(root/'web'/(url[1:] or 'index.html')).read_bytes()
    call('/favicon.ico',status=204)
    call('/brain/studio.py',status=404)
    query=b'{"op":"catalog"}'
    catalog=json.loads(call('/api/studio',query))
    assert catalog['version']=='1.0.0-rc.1' and catalog['bankOnly']
    assert catalog['live'] is catalog['release'] is False
    call('/api/studio',query,origin='https://example.invalid',status=403)
    bad=json.loads(call('/api/studio/reopen',b'{"op":"mcu63","action":"open","boards":100,"archive":"bad"}'))
    assert bad['status']=='BLOCKED' and bad['release'] is False
    print('HANDLERS MATCH | static, catalog, invalid file and origin | in memory only',flush=True)
    if export_dir is not None:
        import check78
        check78.verify(export_dir.resolve())
        print('RC1 EXPORT CHECK MATCH | release=false')
    if native is not None:
        import check63
        if not check63.audit_native(native.resolve()):
            raise SystemExit('INCOMPLETE native evidence')
        print('RC1 NATIVE STRUCTURE MATCH | inspect DRC, airwires and tab evidence separately')
    else:
        print('New native evidence not checked by this command')


if __name__=='__main__':
    if len(sys.argv) not in (2,3,4):
        raise SystemExit('verify81.py CostPilot [exports [native]]')
    verify(*map(Path,sys.argv[1:]))
