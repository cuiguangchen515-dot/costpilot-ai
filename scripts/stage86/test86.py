"""Throwaway fixtures test decision logic only. No generated data are operator evidence."""
from batch86 import *
import tempfile,shutil,copy
from bridge import split_record,dump

def control(base,old,ret):
    count=0
    def bad(label,fn):
        nonlocal count
        try:fn()
        except (ValueError,KeyError):count+=1;print('rejected',label);return
        raise AssertionError('FALSE_ACCEPT '+label)
    def change(doc,k,field,value):
        items(pcb_of(doc),k)[0][1][field]=value
    for n in NAMES:
        verify(base,n)
        src=base/'projects'/('CP86_'+n+'.epro2')
        target=docs(src);d=read(base/'proof'/n/'routes.json')
        info=read(base/'registry.json')['cases'][n]['bindings']
        def test(label,fn):
            data=copy.deepcopy(target);fn(data)
            bad(n+' '+label,lambda:geometry(data,d,info,filled=False))
        for k,key,value in [('LINE','netName','/ERROR'),('LINE','width',1),('VIA','holeDiameter',2),
                            ('PAD_NET','padNet','BAD'),('POUR','netName','/GND'),('COMPONENT','x',0)]:
            test(k+'.'+key,lambda doc:change(doc,k,key,value))
        test('wrong board outline',lambda doc:items(pcb_of(doc),'POLY')[0][1]['path'].__setitem__(3,100))
        test('missing channel',lambda doc:items(pcb_of(doc),'COMPONENT')[0][1]['attrs'].pop('Channel ID'))
        test('duplicate source',lambda doc:items(pcb_of(doc),'COMPONENT')[0][1]['attrs'].update(items(pcb_of(doc),'COMPONENT')[1][1]['attrs']))
        test('unapproved property',lambda doc:next(q for i,q in items(pcb_of(doc),'ATTR') if q['key']=='Description').update(key='Channel ID'))
        test('silk',lambda doc:next(q for i,q in items(pcb_of(doc),'ATTR') if q['key']=='Designator').update(valueVisible=False))
        def alteredPad(doc):
            a=next(iter(info.values()))
            items(doc['FOOTPRINT',a['Footprint']],'PAD')[0][1]['centerX']+=3
        test('footprint',alteredPad)
        test('unknown global marker',lambda doc:next(v for (k,i),rows in doc.items() if k=='SYMBOL' for _,v in items(rows,'META')).update(title='g_bidirectional'))
        bad(n+' missing refill',lambda:geometry(target,d,info,filled=True))
        fake=copy.deepcopy(target)
        for key,q in items(pcb_of(fake),'POUR'):
            pcb_of(fake).append(('POURED',dump(['POURED',key]),{'pourFill':[{'fill':True,'path':[]}]}))
        bad(n+' empty fill path',lambda:geometry(fake,d,info,filled=True))
        if n=='NODE6':
            test('wrong inner layer',lambda doc:next(q for i,q in items(pcb_of(doc),'LINE') if q['layerId']==16).update(layerId=1))
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/n;f.mkdir()
            raw=(ret/'LDO_A') if n=='LDO2' else old/n
            # Stub web round trip, inside tempdir only. Use historical region records for parser coverage only.
            regions=[v['pourFill'] for i,v in items(pcb_of(docs(raw/'after.epro2')),'POURED')]
            with zipfile.ZipFile(src) as z:
                meta=json.loads(z.read('project2.json'));lines=z.read(meta['title']+'.epru').decode().splitlines()
            meta['title']+='_SYNTHETIC_UNIT_TEST'
            for phase in ['before','after']:
                data=[];scope=None
                for line in lines:
                    a,b=split_record(line);head=json.loads(a)
                    if head['type']=='DOCHEAD':scope=json.loads(b)['docType']
                    data.append(line)
                    if phase=='after' and scope=='PCB' and head['type']=='POUR':
                        data.append(dump(dict(type='POURED',id=dump(['POURED',head['id']])))+'||'+dump(dict(pourFill=regions.pop(0)))+'|')
                with zipfile.ZipFile(f/(phase+'.epro2'),'x') as z:
                    z.writestr('project2.json',dump(meta));z.writestr(meta['title']+'.epru','\n'.join(data))
            shutil.copyfile(raw/'bom.xlsx',f/'bom.xlsx')
            en=read(raw/'schematic.enet')
            (f/'schematic.enet').write_text(dump(en))
            result=evaluate(base,n,f)
            check('OLD_PROJECT' in result['issues'][0],'REPLAY')
            count+=1
            en['projectId']='SIMULATED_TEST_ONLY_'+n
            (f/'schematic.enet').write_text(dump(en))
            result=evaluate(base,n,f)
            check(result['decision']=='FILES_MATCH_PENDING_WEB_EVIDENCE' and not result['release'] and result['nativeDRC']=='UNKNOWN',str(result['issues']))
            (f/'bom.xlsx').unlink()
            check(any(t.startswith('bom ') for t in evaluate(base,n,f)['issues']),'MISSING_BOM')
            count+=1
            e=next(iter(en['components'].values()))
            next(iter(e['pinInfoMap'].values()))['net']='MUTATED'
            (f/'schematic.enet').write_text(dump(en))
            check('PIN_NET' in evaluate(base,n,f)['issues'],'HIDDEN_PIN_ERROR')
            count+=1
            print(n,'synthetic positive pending only, replay, missing BOM and simultaneous bad pin rejected')
    print(count,'negative checks passed. Real web NOT_RUN. release=false')
if __name__=='__main__': control(*map(Path,sys.argv[1:]))
