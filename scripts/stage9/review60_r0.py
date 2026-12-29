"""Audit only the original failed return. No import or execution from the archive."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, sys, zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check60 import a, normalized, strict

PIN='a76918114c557830075d0b3a1a55e4127cc40d43c8f8ed058b904b16cf8a1758'
def sha(b):return hashlib.sha256(b).hexdigest()

def review(path):
    if sha(path.read_bytes())!=PIN:raise ValueError('Only the original Muse S60 return is supported')
    with zipfile.ZipFile(path) as z, TemporaryDirectory() as td:
        assert z.testzip() is None
        def read(k):return z.read('costpilot-s60-return/'+k)
        def docs(k):
            f=Path(td)/Path(k).name
            f.write_bytes(read(k))
            return a.c.docs(f)
        native=docs('native/after.epro2')
        result={'returnSHA256':PIN,'status':'BLOCKED','release':False,'r1Native':'NOT_RUN'}
        for gain in ('G2','G3'):
            name='CP60_SIGNAL_'+gain+'.epro2'
            old=docs(name)
            assert strict(read(name+'.json'))['sha256']==sha(read(name))
            pc=a.c.bridge.pcb_of(old)
            new=a.compose(gain)
            a.audit_links(new,gain)
            fixed=a.c.bridge.pcb_of(new)
            for kind in ('LINE','RULE','PAD_NET','COMPONENT','ATTR','POUR','NET','POLY'):
                assert dict(a.items(pc,kind))==dict(a.items(fixed,kind)),kind
            rule,=[v['ruleContext'] for k,v in a.items(pc,'RULE') if 'viaSize' in k]
            def failures(board):
                bad=[]
                for k,v in a.items(board,'VIA'):
                    hole=v['holeDiameter']
                    ring=(v['viaDiameter']-hole)/2
                    assert rule['minRadius']<=ring<=rule['maxRadius']
                    if not rule['minInner']<=hole/2<=rule['maxInner']:bad.append(k)
                return bad
            assert len(failures(pc))==19 and not failures(fixed)
            for k,v in a.items(pc,'VIA'):
                w=dict(a.items(fixed,'VIA'))[k]
                assert dict(v,holeDiameter=a.b.mil(.52),viaDiameter=a.b.mil(.86))==w
            result[gain]={'archiveSHA256':sha(read(name)),'innerDiameterMinMM':round(2*rule['minInner']*.0254,6),
                          'originalViaFailures':19,'r1OfflineViaFailures':0}
        source,actual=normalized(old),normalized(native)
        assert source.keys()==actual.keys()
        for key in source:
            if source[key]==actual[key]:continue
            assert key[0]=='PCB'
            def kinds(rows):return sorted(k for k,i,v in rows.elements())
            assert kinds(source[key]-actual[key])==['ACTIVE_LAYER','POUR','POUR']
            assert kinds(actual[key]-source[key])==['ACTIVE_LAYER','POUR','POUR','RULE_SELECTOR']
        pcb=a.c.bridge.pcb_of(native)
        pours=dict(a.items(pcb,'POUR'))
        caches=a.items(pcb,'POURED')
        assert len(pours)==2 and len(caches)==4
        assert sum(json.loads(k)[1] not in pours for k,v in caches)==2
        expected=a.c.attrs(pcb)
        projects=set()
        for side in ('schematic','pcb'):
            net=strict(read('native/'+side+'.enet'))
            projects.add(net['projectId'])
            assert len(net['components'])==25
            pins={}
            for uid,rec in net['components'].items():
                props=rec['props']
                ref=props['Designator']
                part,attr=expected[ref]
                assert uid==props['Unique ID']==part['attrs']['Unique ID']
                assert (side=='pcb')==(props.get('PCB Layer')=='TopLayer')
                for field in ('Device','Footprint','Supplier','Nominal'):
                    assert attr[field]==props[field]
                for n,v in rec['pinInfoMap'].items():pins[ref+'.'+n]=v['net']
            assert pins==a.contract()
        assert len(projects)==1 and all(projects)
        result.update(enetPinsPerSide=55,nets=15,parts=25,unboundCaches=2,
                      nativePDFs={k:sha(read('native/'+k+'.pdf')) for k in
                                  ('schematic','schematic_drc','pcb','drc1','closed','reopened','drc_after')})
        return result

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:raise SystemExit('Supply Muse_return_S60.zip without -O')
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
