"""Synthetic field controls are temporary and never used as operator evidence."""
from followup import run,Path,sys,json,check,sha
from bridge import docs,items,pcb_of,attrs,parts,check_symbols,zipfile
from tempfile import TemporaryDirectory
from copy import deepcopy

def reject(fn):
    try:fn()
    except (ValueError,KeyError):return
    raise AssertionError('FALSE_PASS')

def controls(kit,ret):
    with TemporaryDirectory() as td:
        root=Path(td)
        p=root/'test.zip'
        rec=lambda t,i,body:json.dumps({'type':t,'id':i})+'||'+body+'|'
        def probe(kind,i,count=1,t='PRIMITIVE'):
            data=[rec('DOCHEAD','header',json.dumps(dict(docType=kind,uuid='one')))]+[rec(t,i,'')]*count
            with zipfile.ZipFile(p,'w') as z:z.writestr('test.epru','\n'.join(data))
            docs(p)
        idx='["PRIMITIVE","ALL",1]'
        probe('PCB',idx)
        for args in [('PCB',idx,2),('SCH_PAGE',idx),('PCB','["PRIMITIVE","ALL",2]'),('PCB',idx,1,'LINE'),('PCB',idx,1,'PAD_NET')]:
            reject(lambda:probe(*args))
        print('Scoped empty primitive accepted; 5 invalid record shapes rejected')
        for t in ['standard','direct','guard']:
            f=root/t;f.mkdir();src=ret/t/('raw' if t=='guard' else 'review')
            inp=f/'schematic.enet';inp.write_bytes((src/'after.enet').read_bytes())
            result,status=run(kit,t,f)
            check(status==2 and result['source']['profile']=='PCB_LIKE' and 'SCHEMATIC_ENET_REQUIRED' in result['error'],'ORIGINAL_NETLIST')
            # Fixture only. Substitute explicitly synthetic fields to exercise branch logic.
            doc=json.loads(inp.read_bytes());pro=src/'after.epro2';symbols=check_symbols(pro,inp)
            for j,c in enumerate(doc['components'].values()):
                c.pop('footprintAttrKeys',None);a=c['props'];r=a['Designator']
                a.pop('Datasheet',None) # PCB export carries a blank field absent from the reference SCH profile
                a['Symbol']=symbols[r]['symbol'];a['Name']=a['DeviceName']
                if t=='guard':a['Channel ID']='SIMULATION_ONLY_'+str(j)
            for fault in ['project','channel','symbol','model','net','bom','marker','name']:
                d=deepcopy(doc)
                c=next(c for c in d['components'].values() if c['props']['Designator']=='U1')
                a=c['props']
                if fault=='project':d['projectId']='OTHER'
                if fault=='channel':a['Channel ID']=''
                if fault=='symbol':a['Symbol']='other'
                if fault=='model':a['Value']='AMS1117-3.3'
                if fault=='net':c['pinInfoMap']['1']['net']='WRONG'
                if fault=='bom':a['Add into BOM']='no'
                if fault=='marker':c['footprintAttrKeys']=[]
                if fault=='name':a['Name']='OTHER'
                inp.write_text(json.dumps(d))
                res,code=run(kit,t,f)
                check(code==2 and not list(f.glob('*.epro2')),'FAILED_BLOCK '+fault)
            inp.write_text(json.dumps(doc))
            result,status=run(kit,t,f)
            check(status==(3 if t=='guard' else 0),str(result.get('error') or result.get('comparison',{}).get('issues')))
            if t=='guard':
                copy=f/result['candidate']['file']
                check(sha(copy)==result['candidate']['sha256'],'CANDIDATE_HASH')
                check(run(kit,t,f)[1]==2,'NO_OVERWRITE')
                check(not items(pcb_of(docs(copy)),'POURED'),'CACHED_FILL')
                check(len(result['candidate']['pcbAttributes'])==18,'PATCH_SIZE')
            print(t,'original missing schematic evidence blocked; 8/8 altered inputs rejected; synthetic status',status)
        print('Only simulated positive inputs; no authority for live acceptance.')
if __name__=='__main__':controls(*map(Path,sys.argv[1:]))
