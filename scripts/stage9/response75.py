"""No sockets. Simulate a client that leaves while a response is being written."""
from contextlib import redirect_stderr
from io import BytesIO, StringIO
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'brain'))
from serve_studio import Handler


def tests():
    class Output(BytesIO):
        def __init__(self, fail, exc):
            super().__init__()
            self.fail, self.exc, self.count = fail, exc, 0

        def write(self, payload):
            self.count += 1
            if self.count == self.fail:
                raise self.exc()
            return super().write(payload)

    h = object.__new__(Handler)
    h.request_version = 'HTTP/1.1'
    h.requestline = 'POST /api/studio/reopen HTTP/1.1'
    h.command = 'POST'
    h.path = '/api/studio/reopen'
    for exc in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        for fail in (1,2):
            h.close_connection = False
            h.wfile = Output(fail,exc)
            stderr = StringIO()
            with redirect_stderr(stderr):
                h.send(200,b'payload')
            assert h.close_connection and h.wfile.count == fail
            assert stderr.getvalue().strip() == 'RESPONSE_DISCONNECTED POST /api/studio/reopen 200'
    h.command = 'GET'
    for path,code in [('/favicon.ico',204),('/missing',404),('/',200)]:
        h.wfile = BytesIO()
        h.path = path
        h.do_GET()
        assert b' '+str(code).encode()+b' ' in h.wfile.getvalue().splitlines()[0]
    print('S75 R1 MATCH | 6 simulated write disconnects | 3 local asset responses | no sockets')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Disable -O')
    tests()
