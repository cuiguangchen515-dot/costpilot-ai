"""Only serve the workbench and its JSON endpoint on loopback."""
import argparse, json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from studio import enabled, handle, local, handle_reopen
WEB=Path(__file__).resolve().parents[1]/'web'
ASSETS={'/':('index.html','text/html; charset=utf-8'),'/studio.js':('studio.js','text/javascript'),
        '/studio.css':('studio.css','text/css')}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,code,content=b'',mime='text/plain'):
        try:
            self.send_response(code)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(content)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
            self.end_headers()
            if content:
                self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A disconnect can follow a successful confirm. Never repeat the operation.
            self.close_connection=True
            endpoint=self.path if self.path in ('/api/studio','/api/studio/reopen') else 'asset'
            print('RESPONSE_DISCONNECTED',self.command,endpoint,code,file=sys.stderr,flush=True)
    def do_GET(self):
        if self.path=='/favicon.ico':return self.send(204)
        if self.path not in ASSETS:return self.send(404)
        path,mime=ASSETS[self.path]
        self.send(200,(WEB/path).read_bytes(),mime)
    def do_POST(self):
        if self.path=='/api/intake':
            if not local(self.headers) or self.headers.get('Origin')!='http://'+self.headers.get('Host',''):
                return self.send(403)
            n=self.headers.get('Content-Length','')
            if not n.isdecimal() or len(n)>8 or not 0<int(n)<=24_000_000:return self.send(413)
            from intake import handle as intake_handle
            result=intake_handle(self.rfile.read(int(n)))
            return self.send(200,json.dumps(result,ensure_ascii=False,allow_nan=False).encode(),'application/json')
        importing=self.path=='/api/studio/reopen'
        if (not importing and self.path!='/api/studio') or not local(self.headers):return self.send(403)
        n=self.headers.get('Content-Length','')
        if not n.isdecimal() or len(n)>7 or not 0<int(n)<=(1080000 if importing else 16384):return self.send(413)
        result=(handle_reopen if importing else handle)(self.rfile.read(int(n)))
        self.send(200,json.dumps(result,allow_nan=False).encode(),'application/json')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    if any(not (WEB/name).is_file() for name,_ in ASSETS.values()):
        raise SystemExit('Build first: node frontend/build-studio.cjs')
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print('CostPilot S46-S48 http://127.0.0.1:%d/   live=%s   release=false'%(server.server_port,enabled()),flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
