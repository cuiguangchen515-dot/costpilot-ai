"""Conservative comparison only. Imported copies can have new IDs. Never infers DRC or reopening."""
import sys
from pathlib import Path
if (Path(__file__).parent.parent/'stage4'/'extract.py').is_file() and not (Path(__file__).parent/'extract.py').is_file():
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'stage4'))
from extract import docs,items,props,unique
from verify import sha,read,check
from collections import Counter
import json,zipfile

def key(value):
    if isinstance(value,float):return round(value,3)
    if isinstance(value,list):return tuple(key(x) for x in value)
    return value

def snapshot(path):
    data=docs(path)
    b,=[doc for (kind,_),doc in data.items() if kind=='PCB']
    ids=unique((i,props(b,i)) for i,c in items(b,'COMPONENT'))
    poses=unique((ids[i]['Designator'],tuple(key(c[k]) for k in ('x','y','layerId','angle'))) for i,c in items(b,'COMPONENT'))
    bindings=unique((a['Designator'],(a['Device'],a['Footprint'])) for a in ids.values())
    pads=unique((ids[k[1]]['Designator']+'.'+str(k[2]),v['padNet']) for i,v in items(b,'PAD_NET') for k in [json.loads(i)])
    labels=unique((v['value'],(ids[v['parentId']]['Designator'],)+tuple(key(v[k]) for k in
        ('x','y','layerId','angle','origin','fontSize','strokeWidth','valueVisible','mirror')))
        for _,v in items(b,'ATTR') if v.get('key')=='Designator')
    check(set(labels)==set(poses),'DESIGNATOR_SET')
    pools=unique((i,(v['netName'],v['layerId'])) for i,v in items(b,'POUR'))
    filled=[]
    for ident,entry in items(b,'POURED'):
        kind,parent=json.loads(ident)
        if kind=='POURED' and parent in pools and any(f.get('fill') and f.get('path') for f in entry.get('pourFill',[])):
            filled.append(pools[parent])
    def rows(t,fields):
        return Counter(tuple(key(v[k]) for k in fields.split()) for _,v in items(b,t))
    def line(v):
        endpoints=sorted([(key(v[s+'X']),key(v[s+'Y'])) for s in ('start','end')])
        return v['netName'],v['layerId'],key(v['width']),*endpoints
    return dict(labels=labels,poses=poses,bindings=bindings,pads=pads,lines=Counter(line(v) for _,v in items(b,'LINE')),
        vias=rows('VIA','netName centerX centerY holeDiameter viaDiameter viaType'),
        outlines=rows('POLY','layerId path width'),pours=rows('POUR','netName layerId path keepIsland'),
        extra=Counter(t for t,i,v in b if t not in {'POURED','TEARDROP','META','CANVAS','PREFERENCE','ACTIVE_LAYER'})),len(items(b,'POURED')),sorted(filled)==[('GND',1),('GND',2)]

def enet_snapshot(path):
    def distinct(pairs):
        out={}
        for k,v in pairs:
            check(k not in out,'ENET_DUPLICATE_KEY')
            out[k]=v
        return out
    e=json.loads(path.read_bytes(),object_pairs_hook=distinct)
    check(e['version']=='2.0.0','ENET_VERSION')
    comps=unique((v['props']['Designator'],v) for v in e['components'].values())
    pins={}
    for ref,c in comps.items():
        for pin,row in c['pinInfoMap'].items():
            check(pin==row['number'],'ENET_PIN_NUMBER')
            pins[ref+'.'+pin]=row['net']
    return dict(pads=pins,bindings={ref:(c['props']['Device'],c['props']['Footprint']) for ref,c in comps.items()})

def compare(tag,after,root=None,enet=None):
    if root is None:root=Path(__file__).parent/'jlc'
    check(tag in ('3V3','1V8','555'),'CASE')
    names={'CP_S456_'+tag+s+'.epro2' for s in ('_REVIEW','_R1')}
    rec,=[x for x in read(root/'readback.json') if x['file'] in names]
    orig=root/rec['file']
    check(sha(orig)==rec['sha256'],'REFERENCE_CHANGED')
    a,_,_=snapshot(orig);b,n,filled=snapshot(after)
    diff=[k for k in a if a[k]!=b[k]]
    ediff=[]
    if enet is not None:
        ediff=['enet.'+k for k,v in enet_snapshot(enet).items() if v!=a[k]]
        diff.extend(ediff)
    same=sha(orig)==sha(after)
    return dict(case=tag,reference=orig.name,afterSha256=sha(after),diff=diff,identicalFile=same,fillRecords=n,
        twoGndFills=filled and n==2,enetComparison='NOT_RUN' if enet is None else ('REVIEW' if ediff else 'MATCH'),
        fieldComparison='REVIEW' if diff else 'MATCH',
        evidence='REVIEW' if diff or same or n!=2 or not filled else 'CHECK_DRC_AND_LOGS',
        nativeDrc='UNKNOWN',reopened='UNKNOWN',release=False)
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('case',choices=['3V3','1V8','555'])
    ap.add_argument('after',type=Path)
    ap.add_argument('--reference',type=Path)
    ap.add_argument('--enet',type=Path)
    args=ap.parse_args()
    try:r=compare(args.case,args.after,args.reference,args.enet)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,zipfile.BadZipFile) as e:
        r=dict(case=args.case,evidence='REVIEW',fieldComparison='UNKNOWN',release=False,error=type(e).__name__,detail=str(e)[:180])
    print(json.dumps(r,indent=2))
    sys.exit(2 if r['evidence']=='REVIEW' else 0)
