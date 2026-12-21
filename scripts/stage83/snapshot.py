"""Package only non-import snapshots. Remove preview files and DOCHEAD user/client data."""
from followup import fingerprint,sha,json,Path,sys,check
from bridge import docs,dump,split_record,zipfile

def prepare(ret,out):
    out.mkdir(exist_ok=False)
    index={}
    for t in ['standard','direct','guard']:
        f=ret/t/('raw' if t=='guard' else 'review')
        p=f/'after.epro2';dest=out/(t+'.snapshot')
        with zipfile.ZipFile(p) as z:
            meta=json.loads(z.read('project2.json'))
            name=meta['title']+'.epru'
            raw=z.read(name).decode()
        check(not any(meta.get(a) for a in ('introduction','description')),'EXTRA_INFO')
        data=[];secrets=set()
        for line in raw.splitlines():
            if not line.strip():continue
            h,b=split_record(line)
            if json.loads(h)['type']=='DOCHEAD':
                v=json.loads(b)
                secrets.update([v['client'],*v['user'].values()])
                v['user']={'uuid':'0'*32};v['client']='0'*16
                line=h+'||'+dump(v)+'|'
            data.append(line)
        doc='\n'.join(data)+'\n'
        check(not any(x in doc for x in secrets if isinstance(x,str) and len(x)>4),'REDACTION')
        with zipfile.ZipFile(dest,'x') as z:
            for label,s in [('project2.json',dump(meta)),(name,doc)]:
                z.writestr(zipfile.ZipInfo(label,(2026,12,18,0,0,0)),s.encode(),compress_type=zipfile.ZIP_DEFLATED)
        check(docs(dest)==docs(p),'CONTENT_DRIFT')
        index[t]=dict(title=meta['title'],originalSHA=sha(p),snapshotSHA=sha(dest),projectHash=fingerprint(f/'after.enet'))
    (out/'index.json').write_text(json.dumps(index,indent=2))
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
