"""CP66: verify exact browser receipts, native four-layer records, fills and ENETs."""
from pathlib import Path
import sys,json,base64,hashlib,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from accept66 import a,rpc
from providers import strict
from reentry22 import normalized


def verify_exports(folder):
    prev=None
    for mode,cmd in [('2L','优化双层布局'),('4L','改为四层板')]:
        name=a.PREFIX+mode+'.epro2'
        path=folder/name
        raw=path.read_bytes()
        saved=strict((folder/(name+'.json')).read_bytes())
        project=a.recover(base64.b64encode(raw).decode(),100)
        assert project['file']==name
        view=rpc('preview',boards=100,before=prev,text=cmd)
        expect=dict(ticket=view['ticket'],info=view['info'],sha256=hashlib.sha256(raw).hexdigest())
        assert a.digest(expect)==a.digest(saved),name
        prev=project['archive']
    print('MATCH CP66 exports | 2L -> 4L, two archives and receipts. Native not covered.')


def verify_native(native):
    path=native/'after.epro2'
    with zipfile.ZipFile(path) as z:
        assert len(z.namelist())==len(set(z.namelist()))<=20 and sum(i.file_size for i in z.infolist())<24000000
        assert strict(z.read('project2.json'))['title']=='CP66_MCU_4L'
        assert [n for n in z.namelist() if n.endswith('.epru')]==['CP66_MCU_4L.epru']
    d=a.c.docs(path)
    ref=a.compose('4L')
    def active(doc):
        layer,=a.items(a.c.bridge.pcb_of(doc),'ACTIVE_LAYER')
        assert layer[1]['layerId'] in a.LAYERS['4L']
        return layer[1]
    active(d)['layerId']=active(ref)['layerId']
    actual,expected=normalized(d),normalized(ref)
    if actual!=expected:
        for key in actual.keys()|expected.keys():
            if key not in actual or key not in expected:print('DOCUMENT MISSING OR EXTRA',key[0])
            elif actual[key]!=expected[key]:
                for label,rows in [('missing',expected[key]-actual[key]),('extra',actual[key]-expected[key])]:
                    print(key[0],label,[(kind,uid) for kind,uid,_ in rows][:12])
        raise ValueError('Native drift')
    a.audit(d,'4L')
    pcb=a.c.bridge.pcb_of(d)
    areas=dict(a.items(pcb,'POUR'))
    fills=a.items(pcb,'POURED')
    assert len(fills)==4 and {json.loads(k)[1] for k,v in fills if v['pourFill']}==set(areas),'FILL_CACHE'
    assert {p['layerId']:p['netName'] for p in areas.values()}==a.POWER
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
        assert pins==a.m.contract('LED'),side+' net mismatch'
    assert len(projects)==1 and all(projects)

    print('MATCH CP66 native structure | 4 layers / 4 fills / 11 parts / 28 pins / 9 nets. Separately review DRC, airwires and tabs.')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:raise SystemExit('python -I -S -B check66.py return')
    folder=Path(sys.argv[1])
    verify_exports(folder)
    if not all((folder/'native'/n).is_file() for n in ('after.epro2','schematic.enet','pcb.enet')):
        print('PENDING native files')
        raise SystemExit(2)
    verify_native(folder/'native')
