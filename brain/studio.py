"""Local S9 adapter. Keep authority over turns, revision and generation on the server."""
import base64, hashlib, json, os, re, secrets, tempfile
from pathlib import Path
from threading import Lock
from time import monotonic
import core_tools as core
import quality
from reprice import estimate
from editor import Editor, SHAPES
from dispatcher import Dispatcher
from providers import DeepSeek, Mock, Failure, settings, strict

def fail(reason):
    return core.result('BLOCKED',reason=reason)

def enabled():
    if os.getenv('COSTPILOT_ALLOW_LIVE')!='1' or (core.HERE/'OFFLINE_ONLY').exists():
        return False
    try:
        return settings()[2]=='deepseek-flash'
    except Failure:
        return False

def local(h):
    host=h.get('Host','')
    return (re.fullmatch(r'(localhost|127\.0\.0\.1)(:\d{1,5})?',host)
            and h.get('Origin') in ('http://'+host,'http://localhost:5173','http://127.0.0.1:5173')
            and h.get('X-CostPilot')=='s9'
            and h.get('Content-Type','').split(';')[0]=='application/json')

def geometry(path):
    import rc_sheet
    doc=core.docs(path)
    pc=core.bridge.pcb_of(doc)
    extra={'schematic':rc_sheet.preview(doc)} if rc_sheet.active(doc) else {}
    def mm(x):return round(x*.0254,4)
    return dict(**extra,lines=[[mm(a['startX']),-mm(a['startY']),mm(a['endX']),-mm(a['endY']),mm(a['width']),
                        a['netName'],a['layerId']] for _,a in core.items(pc,'LINE')],
                vias=[[mm(a['centerX']),-mm(a['centerY']),mm(a['viaDiameter']),a['netName']]
                      for _,a in core.items(pc,'VIA')],
                refs=[[ref,mm(c['x']),-mm(c['y'])] for ref,(c,_) in core.attrs(pc).items()])

def prices():
    raw=os.getenv('COSTPILOT_PRICE_BOOK')
    if not raw:return None
    p=Path(raw).resolve()
    if p.is_relative_to(core.ROOT) or not p.is_file() or p.stat().st_size>262144:
        raise ValueError('PRICE_BOOK')
    return strict(p.read_bytes())

class Studio:
    def __init__(self,clock=monotonic):
        self.sessions={}
        self.lock=Lock()
        self.clock=clock

    def respond(self,data):
        if not self.lock.acquire(False):return fail('BUSY')
        try:
            self.sessions={k:s for k,s in self.sessions.items() if self.clock()-s['at']<1800}
            return self.run(data)
        except Exception:
            return fail('PROCESSING_ERROR')
        finally:self.lock.release()

    def run(self,d):
        if type(d)!=dict:return fail('BAD_REQUEST')
        if d=={'op':'catalog'}:
            return dict(core.list_circuits(),live=enabled(),model='deepseek-flash',version='1.0-preview.1',bankOnly=(core.HERE/'BANK30_ONLY').exists())
        op=d.get('op')
        if op=='reopen':
            if set(d)!={'op','archive'}:return fail('BAD_REQUEST')
            if len(self.sessions)>=64:return fail('CAPACITY')
            from reentry22 import load
            try:
                r=load(d['archive'])
            except Exception:
                return fail('UNSUPPORTED_IMPORT')
            params=r['parameters']
            token=secrets.token_urlsafe(32)
            editor=Editor(params['id'],r['file'],base64.b64decode(r['archive'],validate=True))
            self.sessions[token]=dict(engine=Dispatcher(None),revision=1,provider='mock',params=params,
                                      editor=editor,at=self.clock(),issued=True)
            return dict(r,session=token,revision=1)
        shapes={**SHAPES,'assess':{'count','version','sha256','demo'},'reprice':{'count','version','sha256','demo'},'ask':{'provider','text','confirmed'},'quote':{'count'},'demo':{'count'},'generate':set(),'reset':set()}
        if type(op)!=str or op not in shapes or set(d)!=shapes[op]|{'op','session','revision'}:
            return fail('BAD_REQUEST')
        token,rev=d['session'],d['revision']
        if type(token)!=str or type(rev)!=int:return fail('BAD_REQUEST')
        if not token and op=='ask' and rev==0:
            if len(self.sessions)>=64:return fail('CAPACITY')
            token=secrets.token_urlsafe(32)
            s=dict(engine=Dispatcher(None),revision=0,provider=d['provider'],params=None,issued=False)
        else:
            s=self.sessions.get(token)
            if not s:return fail('SESSION_EXPIRED')
        if s['revision']!=rev:return fail('STALE_REVISION')
        if op=='reset':
            del self.sessions[token]
            return core.result('RESET')
        engine=s['engine']
        if op=='ask':
            mode=d['provider']
            if mode not in ('mock','deepseek') or mode!=s['provider']:return fail('MODE_LOCKED')
            if mode=='deepseek' and (not enabled() or d['confirmed'] is not True):return fail('LIVE_DISABLED')
            if mode=='mock' and d['confirmed'] is not False:return fail('BAD_REQUEST')
            text=d['text']
            if rev>=12:return fail('TURN_LIMIT')
            if type(text)!=str or not text.strip() or len(text)>2000 or re.search(
                    r'(?i)sk-[\w-]{6,}|api[ _-]?key|bearer\s|authorization|github_pat_|gh[pousr]_|-----BEGIN|密码|密钥',text):
                return fail('INPUT_REJECTED')
            s.update(params=None,issued=False,editor=None)
            r=engine.ask(Mock() if mode=='mock' else DeepSeek(),text,'validate')
            if r['status']=='VALID':s['params']=dict(r['parameters'])
            s.update(at=self.clock(),revision=rev+1)
            self.sessions[token]=s
            return dict(r,session=token,revision=rev+1,provider=mode,
                        model='deepseek-flash' if mode=='deepseek' else 'offline-rules')
        q=s['params']
        if not q:return fail('VALIDATION_REQUIRED')
        editor=s.get('editor')
        if op in SHAPES:
            if not editor:return fail('GENERATION_REQUIRED')
            result=editor.run(d)
            s['at']=self.clock()
            return result
        if op in ('reprice','assess'):
            if not editor:return fail('GENERATION_REQUIRED')
            if type(d['version'])!=int or d['version']!=editor.version or d['sha256']!=editor.stack[-1].digest:
                return fail('STALE_EDIT')
            if type(d['count'])!=int or not 1<=d['count']<=9999:return fail('INVALID_COUNT')
            if type(d['demo'])!=bool:return fail('BAD_REQUEST')
            if op=='reprice' and editor.family not in ('RC','LED'):return fail('NO_EDIT_PROFILE')
            try:
                book=None if d['demo'] else prices()
            except (ValueError,OSError):return fail('INVALID_PRICE_BOOK')
            from decision15 import calculate
            result=(calculate if op=='assess' else estimate)(q, editor, d['count'], d['demo'], book)
            s['at']=self.clock()
            return dict(result,revision=rev)
        if op in ('quote','demo'):
            if editor and editor.plans:
                return core.result('QUOTE_INCOMPLETE',rows=[],reason='EDITED_BOM')
            n=d['count']
            if type(n)!=int or not 1<=n<=9999:return fail('INVALID_COUNT')
            if op=='demo':
                empty=core.cost_tiers(dict(q,count=n))
                if not empty.get('rows'):return dict(empty,revision=rev,count=n,sourceOfCount='user',demo=(op=='demo'))
                book={'prices':{item['supplier']:['1.00','2.00'] for row in empty['rows'] for item in row['items']},
                      'source':'模拟单价 A 1 元 / B 2 元'}
            try:
                if op=='quote':book=prices()
            except (ValueError,OSError):return fail('INVALID_PRICE_BOOK')
            return dict(core.cost_tiers(dict(q,count=n),book,_demo=(op=='demo')),revision=rev,count=n,sourceOfCount='user',demo=(op=='demo'))
        if s['issued']:return fail('ALREADY_GENERATED')
        s['issued']=True
        with tempfile.TemporaryDirectory() as directory:
            engine.out=Path(directory)
            engine.trace=[]
            if engine.validate(q)['status']!='VALID':return fail('VALIDATION_REQUIRED')
            r=engine.generate(q)
            if r['status']!='GENERATED':return fail('GENERATION_STOPPED')
            project=engine.out/r['file']
            content=project.read_bytes()
            if hashlib.sha256(content).hexdigest()!=r['sha256']:return fail('HASH_MISMATCH')
            s['editor']=Editor(q['id'],project.name,content)
            materials=[]
            if q['id'] in ('ADC','NODE','RC'):
                import materials99
                materials=materials99.inspect(core.docs(project),q['id'])['rows']
            if q['id'] in ('ADC','NODE'):
                import sheet18
                r['diagram']=sheet18.view(core.docs(project))
            return dict(r,materialRows=materials,quality=quality.assess(project),revision=rev,trace=engine.trace,geometry=geometry(project),
                        archive=base64.b64encode(content).decode('ascii'))

service=Studio()
def handle_reopen(raw):
    if len(raw)>1080000:return fail('TOO_LARGE')
    try:
        body=strict(raw.decode('utf-8'))
        if not isinstance(body,dict):return fail('BAD_REQUEST')
        if body.get('op')=='dialog72':
            from dialog72 import respond
            return respond(body)
        if body.get('op')=='compare78':
            from compare78 import respond
            return respond(body)
        if body.get('op')=='parts69':
            from procure69 import respond
            return respond(body)
        if body.get('op')=='layout66':
            from layout66 import respond
            return respond(body)
        if body.get('op')=='mcu63':
            from mcu63 import respond
            return respond(body)
        if body.get('op')=='active60':
            from active60 import respond
            return respond(body)
        if body.get('op') in ('native54','native57'):
            from native54 import respond
            return respond(body)
        if body.get('op')=='choice51':
            from choice51 import respond
            return respond(body)
        if body.get('op')=='board48':
            from board48 import respond
            return respond(body)
        if body.get('op')=='budget45':
            from budget45 import respond
            return respond(body)
        if body.get('op')=='header42':
            from header40 import respond
            return respond(body)
        if body.get('op')=='source39':
            from optimize39 import respond
            return respond(body)
        if body.get('op')=='review36':
            from review36 import respond
            return respond(body)
        if body.get('op')=='mix33_import':
            from flow33 import respond
            return respond(body)
        if body.get('op')=='bank30_import':
            from flow30 import respond
            return respond(body)
        if body.get('op') in ('inventory','polish'):
            from native25 import process
            try:return process(body)
            except Exception as exc:
                if str(exc)=='ALREADY_STYLED':return fail('ALREADY_STYLED')
                return fail('UNSUPPORTED_IMPORT')
        if body.get('op')!='reopen':return fail('BAD_REQUEST')
    except (ValueError,UnicodeError,RecursionError):return fail('BAD_JSON')
    return service.respond(body)


def handle(raw):
    if len(raw)>16384:return fail('TOO_LARGE')
    try:
        obj=strict(raw.decode('utf-8'))
        json.dumps(obj,ensure_ascii=False).encode()
    except (ValueError,UnicodeError,RecursionError):return fail('BAD_JSON')
    if isinstance(obj,dict) and obj.get('op')=='mix33':
        from flow33 import respond
        return respond(obj)
    if isinstance(obj,dict) and obj.get('op')=='bank30':
        from flow30 import respond
        return respond(obj)
    return service.respond(obj)
