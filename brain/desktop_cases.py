"""Offline acceptance: folder data is synthesized in temporary storage, never opened in EDA."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
import core_tools as c
from dispatcher import Dispatcher
import bus_layout
import desktop98
import folder98 as f
import quality

CASES=('RC','BUS4','BUS6')

def build(key,folder):
    f.need(key in CASES,'CASE')
    cases=f.parse((c.HERE/'demands.json').read_bytes())
    row=cases[1 if key=='RC' else 3]
    params=row['parameters']
    if key=='BUS6':
        params['layers']=6
        row['text']=row['text'].replace('四层','六层')
    with TemporaryDirectory() as t:
        engine=Dispatcher(Path(t))
        engine.user(row['text'])
        f.need(engine.validate(params)['status']=='VALID','VALIDATION')
        result=engine.generate(params)
        f.need(result['status']=='GENERATED','GENERATION')
        src=Path(t)/result['file']
        name='CP98_'+key
        if key=='RC':
            d=c.docs(src)
            for (kind,_),rows in d.items():
                if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
                    f.single(c.items(rows,'META'))[1]['title']=name
            import rc_sheet
            rc_sheet.stamp(d,name)
            rc_sheet.audit(d)
            dest=folder/(name+'.epro2')
            c.bridge.encode(src,d,dest)
        else:
            dest,_,_=bus_layout.make(src,folder,name,params['layers'])
        g=quality.assess(dest)
        f.need(g['gate']=='PENDING_NATIVE_DRC','QUALITY')
        f.need(any((rc_sheet.REV if key=='RC' else c.OUTPUT_VERSION) in v['value'] for _,v in c.items(c.page(c.docs(dest)),'TEXT')),'HEADER')
        return dest

def synthetic(src,root):
    # Minimal parser fixture, NOT a desktop project. Does not contain external identities.
    with zipfile.ZipFile(src) as z:
        d=f.docs(z.read(f.single(n for n in z.namelist() if n.endswith('.epru'))))
    table={kind:(uid,rows) for (kind,uid),rows in d.items() if kind in ('BOARD','SCH','SCH_PAGE','PCB')}
    board,sch,page,pcb=[table[n][0] for n in ('BOARD','SCH','SCH_PAGE','PCB')]
    data={'format':'folder','profile':{'boards':{board:{'uuid':board}},'schematics':{sch:{'uuid':sch}},
          'sheets':{page:{'uuid':page,'schematic_uuid':sch}},'pcbs':{pcb:{'uuid':pcb,'board':board}}}}
    idx=root/'fixture.eprj3'
    idx.write_text(json.dumps(data),encoding='utf8')
    for kind,name in [('SCH_PAGE','sch/S/P1.esch2'),('PCB','pcb/A.epcb2')]:
        p=root/name
        p.parent.mkdir(parents=True)
        uid,rows=table[kind]
        with p.open('x',encoding='utf8') as stream:
            def add(h,v):
                stream.write(json.dumps(h)+'||'+json.dumps(v)+'|\n')
            add(dict(type='DOCHEAD'),dict(docType=kind,uuid=uid))
            for i,(t,k,v) in enumerate(rows):
                add(dict(type=t,id=k,ticket=i+1),v)
    return idx

def run(folder):
    folder.mkdir(parents=True)
    for key in CASES:
        src=build(key,folder)
        with TemporaryDirectory() as t:
            idx=synthetic(src,Path(t))
            result=desktop98.report('read',idx,src)
            f.need(result['status']=='PCB_FIELDS_MATCH' and result['cli']=='NOT_RUN','FIXTURE')
            print(key,'SYNTHETIC_FOLDER_MATCH',result['counts'],flush=True)
    print('DESKTOP_FIXTURES_MATCH 3 live=NOT_RUN nativeDRC=NOT_RUN release=false')

if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]))
