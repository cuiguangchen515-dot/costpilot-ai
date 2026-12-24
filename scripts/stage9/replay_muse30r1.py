"""Read-only evidence replay. Usage: python replay_muse30r1.py R1_Muse.zip Muse_return_S30_R1.zip Muse_return_S28_S29_S30.zip"""
import hashlib,json,sys,tempfile,zipfile
from pathlib import Path
from collections import Counter
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'brain'))
import bank28 as b
from reentry22 import normalized
from accept30 import CASES

HASHES=['83ce4377a7daf06e68758d3af53f7dc336d51ee0a8531b901555e23a7281af70',
        '3de38ac8442d46d17295a1e6f1b123faec220331b0f19242f751a52c9acdbb14',
        'f30181a7c977867493693ac22eed21e8ba877ff6c08e3fc69bfaef3a655032e3']

def sha(data):return hashlib.sha256(data).hexdigest()

def load(path):
    return b.c.docs(path)

def board(doc):
    rows=Counter()
    for t,i,v in b.c.bridge.pcb_of(doc):
        if t=='POURED':continue
        if t=='META':v={k:w for k,w in v.items() if k!='title'}
        rows[t,i,json.dumps(v,sort_keys=True,allow_nan=False)]+=1
    return rows

def enet(raw,doc,spec):
    obj=json.loads(raw)
    comps=obj['components']
    pc=b.c.bridge.pcb_of(doc)
    attrs=b.c.attrs(pc)
    assert len(comps)==len(attrs)
    pins={}
    for uid,row in comps.items():
        p=row['props']
        ref=p['Designator']
        c,a=attrs[ref]
        assert uid==c['attrs']['Unique ID']==p['Unique ID']
        assert p['Channel ID']==c['attrs']['Channel ID']
        for key in ('Nominal','Supplier','Device','Footprint'):assert p[key]==a[key]
        for k,v in row['pinInfoMap'].items():pins[ref+'.'+k]=v['net']
    assert pins==b.pins(spec)==b.c.pin_map(pc)
    return obj['projectId']

def pdf(z,name):
    with pymupdf.open(stream=z.read(name),filetype='pdf') as doc:
        return ''.join(''.join(p.get_text().split()) for p in doc)

def replay(paths):
    for p,h in zip(paths,HASHES,strict=True):assert sha(Path(p).read_bytes())==h
    with zipfile.ZipFile(paths[0]) as sent,zipfile.ZipFile(paths[1]) as ret,zipfile.ZipFile(paths[2]) as prior,tempfile.TemporaryDirectory() as td:
        assert ret.testzip() is None and len(set(ret.namelist()))==len(ret.infolist())==17
        dup=[s for s in ('pcb.enet','pcb.png','after.epro2') if ret.read('duo/'+s)==ret.read('quad/'+s)]
        assert len(dup)==3
        audit={'duplicates':dup,'archiveSHA256':HASHES[1],'release':False,'cases':{}}
        for key,_,_,spec,_ in CASES:
            other='quad' if key=='duo' else 'duo'
            title=b.name(spec)
            target=Path(td)/(title+'.epro2')
            target.write_bytes(sent.read('cases/'+target.name))
            doc=load(target)
            b.native_frame(doc)
            old=Path(td)/'previous.epro2'
            old.write_bytes(prior.read('native/'+key+'/after.epro2'))
            assert board(doc)==board(load(old))
            for side in (False,True):assert b.connectivity(doc,spec,side)==len(b.pins(spec))
            sch=other+'/schematic.enet'
            project=enet(ret.read(sch),doc,spec)
            assert title in pdf(ret,key+'/open.pdf')
            s=pdf(ret,key+'/schematic-drc.pdf')
            assert title in s and '完成设计规则检查' in s and '致命错误：0,错误：0，警告：0' in s
            pcb=pdf(ret,key+'/pcb-drc.pdf')
            assert '检查项126项' in pcb and 'DRC检查完成，未发现问题' in pcb and '全部(0)' in pcb
            assert ('网络('+str(len(set(b.pins(spec).values())))+')') in pcb
            assert ('21.999mm' if key=='duo' else '41.999mm') in pcb
            shown='飞线(0)' in pcb
            assert shown==(key=='duo')
            if key=='quad':
                assert project==enet(ret.read('quad/pcb.enet'),doc,spec)
                actual=Path(td)/'quad.epro2'
                actual.write_bytes(ret.read('quad/after.epro2'))
                assert normalized(load(actual))==normalized(doc)
            audit['cases'][key]=dict(title=title,schematicNetlist=sch,matchedPins=len(b.pins(spec)),
                schematicWarnings=0,pcbChecks=126,pcbIssues=0,airwires='0_PDF' if shown else '0_MUSE_NOTES_ONLY',
                previousPCB='MATCH_EXCEPT_TITLE_AND_FILL_CACHE',
                nativeAfter='MATCH_NORMALIZED' if key=='quad' else 'MISSING',
                pcbNetlist='MATCH' if key=='quad' else 'MISSING',
                pcbPNG='PRESENT' if key=='quad' else 'MISSING')
        audit['status']='FUNCTIONAL_CHECKS_PASSED_EVIDENCE_INCOMPLETE'
        return audit

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Do not use -O')
    print(json.dumps(replay(sys.argv[1:]),indent=2))
