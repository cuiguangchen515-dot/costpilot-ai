"""Check reachable Git blobs and index, not local secrets. Only print paths and rule names."""
from pathlib import Path
import argparse, base64, collections, hashlib, io, json, re, subprocess, zipfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--pdf', action='store_true', help='also inspect embedded KiCad PDFs with PyMuPDF')
parser.add_argument('--history', action='store_true', help='scan reachable commits in addition to the index')
args = parser.parse_args()
if args.pdf:
    import fitz
counts = collections.Counter()
errors = set()
rules = {
    'credential': r'(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[a-z0-9_-]{16,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|Bearer\s+[a-z0-9_.-]{16,}',
    'literal': r'''(?:api[_-]?key|access_token|password|passwd|secret|token)["']?\s*[:=]\s*["'][a-z0-9+._=:/-]{6,}["']''',
    'personal path': r'(?:[a-z]:[/\\]+(?:users|documents and settings)|/(?:users|home|root|workspace|mnt/data)/)|file:/{3}',
    'email': r'[\w.+-]{1,80}@[\w.-]+\.[a-z]{2,}',
    'identity': r'''"(?:user_?id|user_?uuid|user_?name|avatar|session_?id|creator_?id|account|team_?uuid|project_?uuid|email)"\s*:\s*"[^"]+"''',
    'private link': r'(?:muse\.ai/files/|https?://[^/\s]+:[^/\s]+@|[?&](?:access_token|sig|x-amz-signature)=)',
}
patterns = {key: re.compile(rx, re.I) for key,rx in rules.items()}

def git(*args):
    return subprocess.check_output(['git','-C',str(root),*args])

def inspect_text(label, text):
    for key, regex in patterns.items():
        if regex.search(text):
            errors.add((label, key))

def inspect_asset(label, data, depth=0):
    if depth > 4 or len(data)>16_000_000:
        raise ValueError('asset size/depth')
    if data.startswith(b'PK\x03\x04'):
        counts['zip']+=1
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.comment or sum(i.file_size for i in z.infolist())>32_000_000:
                raise ValueError('archive metadata/size')
            for info in z.infolist():
                if info.comment or info.extra or info.filename.startswith('/') or '..' in Path(info.filename).parts:
                    raise ValueError('member metadata')
                inspect_text(label,info.filename)
                inspect_asset(label+'!'+info.filename,z.read(info),depth+1)
        return
    if data.startswith(b'%PDF'):
        counts['pdf']+=1
        if args.pdf:
            with fitz.open(stream=data,filetype='pdf') as doc:
                if doc.embfile_names() or doc.metadata.get('author'):
                    errors.add((label,'PDF metadata'))
                inspect_text(label,str(doc.metadata)+str(doc.get_xml_metadata()))
                for page in doc:
                    inspect_text(label,page.get_text()+str(page.get_links()))
        else:
            counts['pdf_not_parsed']+=1
        return
    text=data.decode('utf-8-sig')
    if label.endswith('.json'):
        def unpack(v):
            if isinstance(v,str) and v.startswith('UEsDB'):
                inspect_asset(label+'!inline',base64.b64decode(v,validate=True),depth+1)
                return ''
            if isinstance(v,list):
                return list(map(unpack,v))
            if isinstance(v,dict):
                return {k:unpack(x) for k,x in v.items()}
            return v
        text=json.dumps(unpack(json.loads(text)),ensure_ascii=False)
    if label.endswith('.epru'):
        counts['epru']+=1
        title=Path(label.split('!')[-1]).stem
        def digest(x):
            return hashlib.sha256(x.encode()).hexdigest()
        def local(x):
            return digest('costpilot:local:s87:'+title+x)[:16]
        owners=[(digest(title+s)[:16],{'uuid':digest(title+'-offline')[:32]}) for s in ('-client','-local')]
        owners.append((local('-client'),{'uuid':local('-local')+local('-owner')}))
        headers=0
        for line in text.splitlines():
            if not line.strip():
                continue
            h,end=json.JSONDecoder().raw_decode(line)
            if h['type']=='DOCHEAD':
                head=json.loads(line[end+2:].removesuffix('|'))
                headers+=1
                if (head.get('client'),head.get('user')) not in owners:
                    errors.add((label,'unexpected owner'))
        if not headers:
            raise ValueError('empty document')
        counts['headers']+=headers
    inspect_text(label,text)

def scan():
    paths=set()
    def add(raw):
        for line in raw.split(b'\0'):
            if not line:
                continue
            meta,name=line.split(b'\t',1)
            mode,kind,oid=meta.decode().split()
            if mode not in ['100644','100755'] or kind!='blob':
                raise ValueError('symlink or submodule')
            paths.add((oid,name.decode()))
    add(git('ls-tree','-rz',git('write-tree').decode().strip()))
    if args.history:
        for commit in git('rev-list','--all').decode().splitlines():
            counts['commits']+=1
            add(git('ls-tree','-rz',commit))
            message=git('show','-s','--format=%B',commit).decode()
            inspect_text('commit '+commit[:8],message)
            for address in git('show','-s','--format=%ae%n%ce',commit).decode().splitlines():
                if address!='codex'+'@'+'costpilot.invalid' and not address.endswith('@users.noreply.github.com'):
                    errors.add(('commit '+commit[:8],'review non-public email'))
    for oid,name in sorted(paths):
        counts['versions']+=1
        inspect_text(name,name)
        if re.search(r'(^|/)(\.env[^/]*|\.npmrc|credentials[^/]*|secrets?[^/]*|node_modules|\.venv|private|\.ssh|logs|outputs|Muse_return[^/]*)(/|$)|\.(?:pem|key|p12|pfx|log|har|sqlite|bundle|zip|db)$',name,re.I):
            errors.add((name,'unsafe path'))
        try:
            inspect_asset(name,git('cat-file','blob',oid))
        except Exception as e:
            errors.add((name,'unreadable: '+type(e).__name__))

if __name__=='__main__':
    scan()
    for row in sorted(errors):
        print(*row)
    print(dict(counts),'findings',len(errors))
    raise SystemExit(1 if errors else 0)
