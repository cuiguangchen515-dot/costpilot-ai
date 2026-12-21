"""Evidence audit for the four recorded web exports. Never infer SCH, web DRC or manufacture from CAM."""
import sys,json,zipfile,re
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage87'))
from check87 import CASES,verify87,check,read,sha,unique,net_profile,parts,expected,fingerprint
from gate import xlsx
def pt(x,y):return round(x,4),round(y,4)
def ods(x,y):return tuple(sorted([x,y]))
def sizes(d):
    return {k:pt(p['rect']['x2']-p['rect']['x1'],p['rect']['y2']-p['rect']['y1']) for k,p in d['pads'].items()}
def probe(data,d):
    check(data['lengthUnit']=='mil','PROBE_UNIT')
    def table(k):
        fields=data[k]['fields']
        check(len(set(fields))==len(fields) and all(len(r)==len(fields) for r in data[k]['rows']),'HEADERS')
        return [dict(zip(fields,r)) for r in data[k]['rows']]
    h=d['board']['height']
    loc=unique((q['COMPONENT_NAME'],(*pt(q['X_COORDINATE']*.0254,h+q['Y_COORDINATE']*.0254),q['ANGLE']%360,q['LAYER'])) for q in table('components'))
    check(loc=={r:(v['x'],v['y'],v['angle']%360,'T') for r,v in d['placement'].items()},'COMPONENT_POSE')
    pads=unique((q['PIN_NAME'].replace('_','.'),q) for q in table('pins'))
    dims=sizes(d)
    check(set(pads)==set(d['pads']),'PROBE_COVERAGE')
    for key,q in pads.items():
        ref=d['pads'][key]
        check(q['NET_NAME']==ref['net'] and q['LAYER']=='T' and q['PIN_TYPE']=='SMD' and q['PAD_SHAPE']=='R','PROBE_NET '+key)
        check(pt(q['PIN_X']*.0254,h+q['PIN_Y']*.0254)==pt(*ref['center']),'PROBE_XY '+key)
        check(pt(q['PAD_SIZEX']*.0254,q['PAD_SIZEY']*.0254)==dims[key] and q['PAD_ANGLE']%180==0,'PROBE_SIZE '+key)
    return data['remark']
def parse(text,height):
    check('%FSLAX45Y45*%' in text and '%MOMM*%' in text and text.strip().endswith('M02*'),'GERBER_FORMAT')
    apertures=unique((n,(kind,float(x),float(y or x))) for n,kind,x,y in re.findall(r'%ADD(\d+)([RC]),([\d.]+)(?:X([\d.]+))?\*%',text))
    if text.startswith('G04 Layer: BoardOutlineLayer*') and 'G04 PolygonModel End*' not in text:
        text=text.replace('M02*','G04 PolygonModel End*M02*')
    fields=unique(re.findall(r'G04 (\w+) Start\*(.*?)G04 \1 End\*',text,re.S))
    check(set(fields)<={'Pad','Via','Track','PolygonModel','Copper'},'UNSUPPORTED_SECTION')
    check(text.count(' Start*')==text.count(' End*')==len(fields),'SECTION_COUNT')
    copper=fields.pop('Copper','');regions=copper.count('G36*')
    check(regions==text.count('G36*')==text.count('G37*') and (regions==0 or copper.count('D01*')>=4),'REGION')
    check(re.findall(r'G04 Copper Areas: (\d+)\*',text)==[str(regions)],'REGION_COUNT')
    features={'Pad':Counter(),'Via':Counter(),'Track':Counter(),'PolygonModel':Counter()}
    for k,section in fields.items():
        pos=pen=None
        for line in section.strip().splitlines():
            if not line:continue
            m=re.fullmatch(r'G54D(\d+)\*',line)
            if m:pen=apertures[m[1]];continue
            m=re.fullmatch(r'G01X(-?\d+)Y(-?\d+)D0([123])\*',line)
            check(m and pen,'UNSUPPORTED_PRIMITIVE '+line[:60])
            x,y,op=m.groups();p=pt(int(x)/1e5,height+int(y)/1e5)
            if k in ('Via','Pad'):
                check(op=='3','FLASH')
                features[k][(p,*pen)]+=1
            else:
                check(op!='3' and pen[0]=='C','PATH')
                if op=='1':
                    check(pos is not None,'START')
                    features[k][(ods(pos,p),pen[1])]+=1
                pos=p
    return features,regions
def audit_cam(file,d,phase):
    before=phase=='before';n=d['layers'];w=d['board']['width'];h=d['board']['height']
    with zipfile.ZipFile(file) as z:
        check(len(set(z.namelist()))==len(z.namelist()) and sum(x.file_size for x in z.infolist())<16000000 and z.testzip() is None,'GERBER_ZIP')
        tags=probe(json.loads(z.read('FlyingProbeTesting.json')),d)
        check(tags==(['fly_line'] if before else []),'REMARK')
        layernames=['Gerber_TopLayer.GTL']+['Gerber_InnerLayer%d.G%d'%(i,i) for i in range(1,n-1)]+['Gerber_BottomLayer.GBL']
        check({s for s in z.namelist() if re.search(r'\.(GTL|GBL|G\d+)$',s)}==set(layernames),'STACK')
        vias=Counter(pt(*v['at']) for v in d['vias'])
        for dr in ['Drill_PTH_Through.DRL','Drill_PTH_Through_Via.DRL']:
            text=z.read(dr).decode()
            check('METRIC,LZ,0000.00000' in text and re.findall(r'^T\d+C([.\d]+)',text,re.M)==['0.52000'] and text.strip().endswith('M30'),'DRILL_FORMAT')
            check(Counter(pt(float(x),h+float(y)) for x,y in re.findall(r'^X(-?[\d.]+)Y(-?[\d.]+)$',text,re.M))==vias,'DRILL_XY')
        outline,_=parse(z.read('Gerber_BoardOutlineLayer.GKO').decode(),h)
        edge=[(0,0),(0,h),(w,h),(w,0),(0,0)]
        check(outline['PolygonModel']==Counter((ods(a,b),.05) for a,b in zip(edge,edge[1:])),'EDGE')
        counts=[];filled=[]
        dim=sizes(d)
        for i,name in enumerate(layernames):
            g,r=parse(z.read(name).decode(),h)
            layer=0 if i==0 else 1 if i==n-1 else 2 if i==2 and n==6 else -1
            tracks=Counter((ods(pt(*a),pt(*b)),v['width']) for v in d['traces'] if v['layer']==layer for a,b in zip(v['points'],v['points'][1:]))
            check(g['Track']==tracks and not g['PolygonModel'],'COPPER_LINES '+name)
            pads=Counter((pt(*v['center']),'R',*dim[k]) for k,v in d['pads'].items()) if i==0 else Counter()
            check(g['Pad']==pads,'COPPER_PADS '+name)
            check(g['Via']==Counter((pt(*v['at']),'C',.86,.86) for v in d['vias']),'COPPER_VIAS '+name)
            check(r==int(not before and layer!=2),'FILL '+name)
            counts.append(sum(tracks.values()));filled.append(r)
    return dict(fileSHA=sha(file),layers=n,tracks=counts,regions=filled,probeRemark=tags,probePins=len(d['pads']),vias=len(d['vias']))
def bc(base,f,n):
    verify87(base,n)
    d=read(base/'proof'/n/'routes.json');entry=read(base/'registry.json')['cases'][n];want=expected(d['board'])
    en=f/'schematic.enet';a=parts(en);profile=net_profile(en)
    check(profile['profile']=='PCB_LIKE','NOT_THE_ORIGINAL_PROFILE')
    check(set(a)==set(entry['bindings']),'PARTS')
    for r,v in entry['bindings'].items():
        check(all(a[r].get(k)==w for k,w in v.items() if k!='Symbol') and not a[r].get('Symbol'),'ENET '+r)
        check(a[r]['Convert to PCB']==a[r]['Add into BOM']=='yes','FLAGS '+r)
    raw=read(en)
    check(all(k==v['props']['Unique ID'] for k,v in raw['components'].items()),'UID')
    pins=unique((v['props']['Designator']+'.'+k,q['net']) for v in raw['components'].values() for k,q in v['pinInfoMap'].items())
    check(pins==want and set(raw['designRule']['netRule'])==set(want.values()),'PIN_NET')
    check(all(k==str(q['number']) for v in raw['components'].values() for k,q in v['pinInfoMap'].items()),'PIN_NUMBER')
    b=unique((row['Designator'],row) for row in xlsx(f/'bom.xlsx'))
    check(set(b)==set(a),'BOM_COVERAGE')
    for p in d['board']['parts']:
        r=p['ref'];row=b[r]
        check(row['Value']==p['mpn'] and row['Supplier']==p['supplier'] and row['Footprint']=='CostPilot:'+p['footprint'] and row['Comment']==a[r]['Name'] and row['Quantity']=='1','BOM_PART '+r)
        check(row['Add into BOM']=='yes' and row.get('Convert to PCB')=='','BOM_STATE')
    out=dict(decision='BLOCKED',release=False,projectHash=fingerprint(en),profile='PCB_LIKE',pinNets=len(pins),pcbChannels=len(a),
             bomValues=len(b),blankConvertToPCB=len(b),missingSCHSymbols=len(a),missingNative=['before.epro2','after.epro2'])
    for phase in ('before','after'):out[phase]=audit_cam(f/(phase+'_gerber.zip'),d,phase)
    return out
def review(base,ret):
    out={n:bc(base,ret/n,n) for n in CASES}
    check(len({v['projectHash'] for v in out.values()})==4,'PROJECTS')
    return out
if __name__=='__main__':print(json.dumps(review(*map(Path,sys.argv[1:])),indent=2))
