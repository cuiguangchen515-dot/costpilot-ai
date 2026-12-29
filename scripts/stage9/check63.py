"""Check actual ADC/LED workbench exports, then the LED native board and both ENET files."""
from pathlib import Path
import base64,sys,zipfile,json,hashlib
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'brain')]
from accept63 import rpc,a
from providers import strict
from reentry22 import normalized


def audit(folder):
    prev=None
    for variant,cmd in [('ADC','生成 ADC 采样板'),('LED','PA2 改为状态灯')]:
        name='CP63_MCU_'+variant+'.epro2'
        required=[folder/name,folder/(name+'.json')]
        missing=[f.name for f in required if not f.is_file()]
        if missing:
            print('PENDING workbench downloads:',missing)
            return False
        raw=required[0].read_bytes()
        saved=strict(required[1].read_bytes())
        project=a.recover(base64.b64encode(raw).decode(),100)
        assert project['file']==name
        view=rpc('preview',boards=100,before=prev,text=cmd)
        expect=dict(ticket=view['ticket'],info=view['info'],sha256=hashlib.sha256(raw).hexdigest())
        assert a.digest(expect)==a.digest(saved),'Record does not match '+name
        prev=project['archive']
    print('MATCH S63 exports | 2 archives and receipts, ADC to LED, release=false')
    return audit_native(folder/'native')


def audit_native(native):
    if not __debug__:
        raise ValueError('Disable -O')
    missing=[x for x in ('after.epro2','schematic.enet','pcb.enet') if not (native/x).is_file()]
    if missing:
        print('PENDING native files:',missing)
        return False
    path=native/'after.epro2'
    with zipfile.ZipFile(path) as z:
        assert len(z.namelist())==len(set(z.namelist()))<=20 and sum(i.file_size for i in z.infolist())<24000000
        assert strict(z.read('project2.json'))['title']=='CP63_MCU_LED'
        assert [n for n in z.namelist() if n.endswith('.epru')]==['CP63_MCU_LED.epru']
    d=a.c.docs(path)
    ref=a.compose('LED')
    # Viewing top vs bottom is UI state only. No relaxation of geometry or rule comparison.
    def active(doc):
        layer,=a.items(a.c.bridge.pcb_of(doc),'ACTIVE_LAYER')
        assert layer[1]['layerId'] in (1,2)
        return layer[1]
    active(d)['layerId']=active(ref)['layerId']
    actual,expected=normalized(d),normalized(ref)
    if actual!=expected:
        for key in actual.keys() | expected.keys():
            if key not in actual or key not in expected:print('DOCUMENT MISSING OR EXTRA',key[0])
            elif actual[key]!=expected[key]:
                for label,rows in [('missing',expected[key]-actual[key]),('extra',actual[key]-expected[key])]:
                    print(key[0],label,[(kind,uid) for kind,uid,_ in rows][:12])
        raise ValueError('native drift')
    a.audit_links(d,'LED')
    pcb=a.c.bridge.pcb_of(d)
    areas=dict(a.items(pcb,'POUR'))
    fills=a.items(pcb,'POURED')
    print('POUR / POURED',len(areas),len(fills))
    assert len(fills)==2 and {json.loads(k)[1] for k,v in fills}==set(areas),'missing or orphan pour caches'
    assert {areas[json.loads(k)[1]]['layerId'] for k,v in fills
        if v['pourFill'] and areas[json.loads(k)[1]]['netName']=='GND'}=={1,2}
    expected=a.c.attrs(pcb)
    projects=set()
    for side in ('schematic','pcb'):
        obj=strict((native/(side+'.enet')).read_bytes())
        projects.add(obj['projectId'])
        assert len(obj['components'])==11
        pins={}
        refs=set()
        for uid,rec in obj['components'].items():
            props=rec['props']
            ref=props['Designator']
            assert ref not in refs
            refs.add(ref)
            part,attr=expected[ref]
            assert uid==props['Unique ID']==part['attrs']['Unique ID']
            assert (side=='pcb')==(props.get('PCB Layer')=='TopLayer')
            for field in ('Device','Footprint','Supplier','Nominal'):
                assert attr[field]==props[field],(side,ref,field)
            for num,v in rec['pinInfoMap'].items():pins[ref+'.'+num]=v['net']
        assert refs==set(expected)
        assert pins==a.contract('LED'),side+' net mismatch'
    assert len(projects)==1 and all(projects)
    print('MATCH S63 native structure | 11 parts, 28 pins, 9 nets. Review both DRC rounds and screenshots separately.')
    return True


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:raise SystemExit('python -I -S -B check63.py return')
    if not audit(Path(sys.argv[1])):raise SystemExit(2)
