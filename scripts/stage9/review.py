"""Read-only checks of the S9 workbench downloads. No model, no editor, no upload."""
import hashlib, json, re, sys, tempfile, zipfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'brain'))
from studio import Studio
from providers import strict

def check(ok,code):
    if not ok:raise ValueError(code)

def contents(path):
    with zipfile.ZipFile(path) as z:
        check(len(z.infolist())==2 and sum(x.file_size for x in z.infolist())<12000000,'PROJECT_SIZE')
        return {n:z.read(n) for n in z.namelist()}

def record(path):
    check(path.is_file() and not path.is_symlink() and path.stat().st_size<300000,'MISSING_REPORT')
    r=strict(path.read_bytes())
    check(r['version']=='S9.0' and r['app']=='CostPilot-AI' and r['release'] is False
          and r['nativeDRC']=='NOT_RUN' and set(r)<={'app','version','release','mode','turns','project','quote','nativeDRC'},'FORMAT')
    return r

def replay(folder,tag,texts,expect,provider,quote=None,make=False):
    r=record(folder/(tag+'.json'))
    check(r['mode']==provider and len(r['turns'])==len(texts),'MODE')
    s=Studio()
    state={'session':'','revision':0}
    for text,t,status in zip(texts,r['turns'],expect,strict=True):
        check(t['provider']==provider and t['status']==status and t['release'] is False,'TURN')
        check(t['model']==('deepseek-flash' if provider=='deepseek' else 'offline-rules'),'MODEL')
        check(1<=len(t['attempts'])<=3 and 'session' not in t,'ATTEMPTS')
        ref=s.respond(dict(state,op='ask',text=text,confirmed=False,provider='mock'))
        state={k:ref[k] for k in state}
        check(ref['status']==status,'REFERENCE')
        for k in ('parameters','revision','evidence','observed'):
            check(t.get(k)==ref.get(k),'SOURCE_'+k)
        check(sorted(t.get('missing',[]))==sorted(ref.get('missing',[])),'MISSING')
    check(('quote' in r)==bool(quote) and ('project' in r)==make,'OUTPUT_SET')
    if quote:
        q=s.respond(dict(state,op=quote,count=3))
        check(q==r['quote'] and q['status']==('ESTIMATED' if quote=='demo' else 'QUOTE_INCOMPLETE'),'PRICE')
    if not make:return
    p=r['project']
    name=p['file']
    check(re.fullmatch(r'CPAI1_[A-Z0-9]+_[a-f0-9]{10}\.epro2',name),'NAME')
    src=folder/name
    check(src.is_file() and not src.is_symlink() and src.stat().st_size<2_000_000,'PROJECT_MISSING')
    check(hashlib.sha256(src.read_bytes()).hexdigest()==p['sha256'],'PROJECT_HASH')
    with patch('core_tools.secrets.token_hex',return_value=src.stem.split('_')[-1]):
        generated=s.respond(dict(state,op='generate'))
    import base64,io
    check(contents(src)==contents(io.BytesIO(base64.b64decode(generated.pop('archive')))),'PROJECT_DATA')
    generated.pop('geometry')
    generated.pop('sha256')
    generated['quality']['sha256']=p['sha256']
    check({k:v for k,v in p.items() if k!='sha256'}==generated,'PROJECT_META')
    return name

def review(folder,live=False):
    cases=strict((ROOT/'brain/demands.json').read_bytes())
    items=set()
    def run(tag,*args):
        name=replay(folder,tag,*args)
        if name:
            check(name not in items,'DUPLICATE_PROJECT')
            items.add(name)
        print(tag,'MATCH')
    base=[cases[5]['text'],'30mA']
    if live:
        run('live',base,['NEEDS_INPUT','VALID'],'deepseek','demo',True)
    else:
        for c in cases:
            make=c['status']=='GENERATED'
            run(c['case'],[c['text']],['VALID' if make else c['status']],'mock',None,make)
        for width in ('1366','390'):
            run('missing-'+width,base,['NEEDS_INPUT','VALID'],'mock','quote')
            run('LDO-'+width,base,['NEEDS_INPUT','VALID'],'mock','demo',True)
            f=folder/(width+'.png')
            check(f.is_file() and f.read_bytes().startswith(bytes.fromhex('89504e470d0a1a0a')),'SCREENSHOT_MISSING')
    check(items=={p.name for p in folder.glob('*.epro2')},'EXTRA_PROJECT')
    print('LIVE_RECORDS_MATCH_PENDING_DRC' if live else 'OFFLINE_DOWNLOADS_MATCH',
          'projects='+str(len(items)),'nativeDRC=NOT_RUN release=false')

if __name__=='__main__':
    try:review(Path(sys.argv[1]),'--live' in sys.argv)
    except Exception as e:
        code=str(e) if isinstance(e,ValueError) and re.fullmatch('[A-Za-z_]+',str(e)) else type(e).__name__
        print('BLOCKED',code,'release=false')
        sys.exit(2)
