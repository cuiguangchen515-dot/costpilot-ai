"""Reproduce R1 versus the three historical controls. No KiCad/JLC execution."""
import sys
import math
import json
import hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage813r1'))
import channel as g

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()

def geometry_signature(file):
    return digest(sorted(g.preserved(file).items()))

def fills(file):
    p=g.pcb_of(g.native(file))
    result={}
    for key,record in g.items(p,'POURED'):
        kind,owner=json.loads(key)
        g.check(kind=='POURED' and owner not in result,'POUR_LINK')
        rows=record['pourFill']
        g.check(rows and all(v['fill'] is True and v['path'] for v in rows),'EMPTY_FILL')
        result[owner]=digest([{k:a for k,a in row.items() if k!='id'} for row in rows])
    g.check(set(result)=={i for i,v in g.items(p,'POUR')} and len(result)==2,'BOTH_SIDES_REQUIRED')
    return result

def edge(v,a,b):
    x,y=v['centerX']-a[0],v['centerY']-a[1]
    dx,dy=b[0]-a[0],b[1]-a[1]
    t=max(0,min(1,(x*dx+y*dy)/(dx*dx+dy*dy))) if dx or dy else 0
    return math.hypot(x-t*dx,y-t*dy)-v['viaDiameter']/2

def via_probe(path):
    # Only the two observed straight-edged pre-rebuild polygons are supported.
    p=g.pcb_of(g.native(path))
    layers=dict(g.items(p,'POUR'))
    result={}
    for key,obj in g.items(p,'POURED'):
        zone=layers[json.loads(key)[1]]
        region,=obj['pourFill']
        shape,=region['path']
        g.check(zone['netName']=='GND' and region['strokeWidth']==0 and
                [x for x in shape if isinstance(x,str)]==['L'],'POLYGON_FORMAT')
        pts=[x*10 for x in shape if not isinstance(x,str)]
        vertices=list(zip(pts[::2],pts[1::2]))
        g.check(len(pts)%2==0 and vertices[0]==vertices[-1],'UNCLOSED')
        # The cache uses 10 mil per unit. Check both axes against the POUR extents.
        boundary=[v for v in zone['path'][0] if not isinstance(v,str)]
        for axis in (0,1):
            for fn in (min,max):
                g.check(abs(fn(pts[axis::2])-fn(boundary[axis::2]))<.001,'SCALE')
        for uid,v in g.items(p,'VIA'):
            if v['netName']=='VOUT':
                gap=min(edge(v,a,b) for a,b in zip(vertices,vertices[1:]))
                result[str(zone['layerId'])+':'+uid]=round(gap,6)
    g.check(len(result)==4,'VIA_PAIR_COUNT')
    return result

def analyze(root,history,kit):
    base=root/'before.epro2'
    r=g.baseline(kit,base,root/'schematic.enet',root/'pcb.enet')
    assert r['directMatches']==0 and g.title(base)==g.NAME
    before=fills(base)
    after=[]
    for k in ('PATH','SHEET','BOTH'):
        a=history/k/'before.epro2'
        b=history/k/'after.epro2'
        assert g.preserved(a)==g.preserved(b)
        assert fills(a)==before and via_probe(a)==via_probe(base)
        assert g.physical(g.pcb_of(g.docs(a)))==g.PHYSICAL
        for key in ('RULE','RULE_SELECTOR','POUR','VIA','LINE','PAD_NET'):
            assert dict(g.items(g.pcb_of(g.docs(a)),key))==dict(g.items(g.pcb_of(g.docs(base)),key))
        after.append(fills(b))
    assert after[0]==after[1]==after[2] and all(after[0][k]!=v for k,v in before.items())
    return dict(scope='CP813R1 only',originalSha=g.sha(base),projectHash=r['projectHash'],
                recordDigest=geometry_signature(base),before=before,historicalRebuilt=after[0],
                channels=r['sourceChannels'],viaBoundaryGapMil=via_probe(base),controls=3,release=False)
if __name__=='__main__':
    print(json.dumps(analyze(*map(Path,sys.argv[1:])),indent=2))
