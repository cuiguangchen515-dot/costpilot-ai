"""KiCad sheet-link experiments. No copper edits or generated EPRO2 candidates."""
import json,hashlib,re,sys,zipfile
from pathlib import Path
from collections import Counter
TRIALS=('PATH','SHEET','BOTH')
BASE='CP85_LDO_A'
SHA='401c4c4c7da453d61c4f60dae2d00395053a5da45c23675f0805827a87bd1acf'
def check(v,label):
    if not v:raise ValueError(label)
def sha(b):return hashlib.sha256(b).hexdigest()
def name(case):return 'CP813_'+case+'_'+SHA[:8]
def files(path):
    with zipfile.ZipFile(path) as z:
        check(len(z.namelist())==len(set(z.namelist()))==10 and sum(i.file_size for i in z.infolist())<3000000,'CONTENTS')
        return {k:z.read(k) for k in z.namelist()}
def refs(s):
    check('(global_label ' not in s and 'Channel ID' not in s,'GLOBAL_OR_CHANNEL')
    uid=r'([a-f0-9-]{36})'
    root=re.search(r'^\(kicad_sch [^\n]*?\(uuid '+uid+r'\)',s)[1]
    pairs=re.findall(r'\(symbol \(lib_id "Stage7:[^"]+"\)[^\n]+?\(uuid '+uid+r'\)\s+\(property "Reference" "(\w+)"',s)
    check(len(pairs)==len(set(k for k,v in pairs))==5 and {v for k,v in pairs}=={'C1','C2','U1','J1','J2'},'SYMBOL_MAP')
    check(s.count('(symbol (lib_id "Rail:')==12,'RAILS')
    return root,dict(pairs)
def normalize(contents,case,reverse):
    stem=name(case)
    old,new=(stem,BASE) if reverse else (BASE,stem)
    data={k.replace(old,new):v.replace(old.encode(),new.encode()) for k,v in contents.items()}
    root,table=refs(data[new+'.kicad_sch'].decode())
    pcb=new+'.kicad_pcb'
    t=data[pcb].decode()
    check('Channel ID' not in t and 'property "Datasheet"' not in t,'CUSTOM_FIELD')
    found=re.findall(r'\(property "Reference" "(\w+)"[^\n]*.*?\(path "([^"]+)"\)',t,re.S)
    check(len(found)==5 and t.count('(path "')==5,'COUNT')
    metadata='\n\t\t(sheetname "/")\n\t\t(sheetfile "'+new+'.kicad_sch")'
    for uid,ref in table.items():
        basic='(path "/'+uid+'")'
        modified=('(path "/'+root+'/'+uid+'")' if case!='SHEET' else basic)+(metadata if case!='PATH' else '')
        a,b=(modified,basic) if reverse else (basic,modified)
        check(t.count(a)==1 and (ref,a.split('"')[1]) in found,'BAD_LINK '+ref)
        t=t.replace(a,b)
    data[pcb]=t.encode()
    return data
def build(baseline,folder):
    check(sha(baseline.read_bytes())==SHA,'BASELINE_SHA')
    source=files(baseline)
    ref={k:sha(v) for k,v in source.items()}
    for case in TRIALS:
        data=normalize(source,case,False)
        dest=folder/'projects'/(name(case)+'.zip')
        with zipfile.ZipFile(dest,'x') as z:
            for k,v in sorted(data.items()):
                z.writestr(zipfile.ZipInfo(k,(2026,12,19,0,0,0)),v,compress_type=8)
    (folder/'reference.json').write_text(json.dumps(ref,indent=2))
    verify(folder)
def verify(folder):
    reference=json.loads((folder/'reference.json').read_bytes())
    for case in TRIALS:
        path=folder/'projects'/(name(case)+'.zip')
        normal=normalize(files(path),case,True)
        check({k:sha(v) for k,v in normal.items()}==reference,'OUT_OF_SCOPE '+case)
        print(case,'5 path links, 12 rail signs, baseline restored 10/10',sha(path.read_bytes()))
if __name__=='__main__':
    if len(sys.argv)==3:build(*map(Path,sys.argv[1:]))
    else:verify(Path(sys.argv[1]))
