"""Read-only S4 fixture extractor, restricted to three audited JLC project variants."""
import hashlib,json,re,sys,zipfile
from pathlib import Path
from collections import defaultdict

def need(val,what):
    if not val: raise ValueError(what)

def unique(entries):
    d={}
    for k,v in entries:
        need(k not in d,'duplicate '+str(k))
        d[k]=v
    return d

def split_record(line):
    # A final empty BLOB in Web 4.1.128 ends in the delimiter alone.
    # Consume the header as JSON so even embedded "||" in IDs is unambiguous.
    _,end=json.JSONDecoder().raw_decode(line)
    need(line[end:end+2]=='||','EPRU_DELIMITER')
    body=line[end+2:].removesuffix('|')
    return line[:end],body

def docs(path):
    with zipfile.ZipFile(path) as z:
        entry,=[n for n in z.infolist() if n.filename.endswith('.epru')]
        need(entry.file_size<16_000_000,'size')
        lines=z.read(entry).decode().splitlines()
    result={}
    key=None
    config_meta_seen=False
    layer_settings=set()
    for line in lines:
        if not line.strip(): continue
        raw,v=split_record(line)
        h=json.loads(raw)
        # Web 4.1.128 can emit a bodyless META for the CONFIG document.
        # No other document type, including PCB and DEVICE, inherits this exception.
        # A bodyless ALL/layer 1 display record occurred on a round-tripped
        # PCB. It is not a copper primitive. No wildcard for arbitrary empty rows.
        if h['type']=='PRIMITIVE' and key and key[0]=='PCB' and h.get('id')=='["PRIMITIVE","ALL",1]':
            need(key not in layer_settings,'EPRU_DUPLICATE PCB ALL 1')
            layer_settings.add(key)
            if not v:
                need(line.endswith('|||'),'EPRU_EMPTY PRIMITIVE')
                continue
        if h['type']=='META':
            if key==('CONFIG','CONFIG'):
                need(not config_meta_seen,'EPRU_DUPLICATE CONFIG META')
                config_meta_seen=True
            if not v:
                need(key==('CONFIG','CONFIG') and h.get('id')=='META','EPRU_EMPTY META')
                continue
        need(v or h['type'] in ('BLOB','NET','RULE_SELECTOR'),'EPRU_EMPTY '+h['type'])
        v=json.loads(v) if v else None
        if h['type']=='META':need(isinstance(v,dict),'EPRU_INVALID META')
        if h['type']=='DOCHEAD':
            key=v['docType'],v['uuid']
            need(key not in result,'duplicate document')
            result[key]=[]
        elif v:result[key].append((h['type'],h.get('id'),v))
    return result

def items(doc,kind):
    return [(i,o) for k,i,o in doc if k==kind]

def props(doc,i):
    return unique((a['key'],a['value']) for _,a in items(doc,'ATTR') if a.get('parentId')==i and a['key'] in ('Device','Designator','Footprint','Manufacturer Part','Supplier Part','Unique ID'))

def mm(x):return round(x*.0254,6)

# Conservative extents in mil for audited footprints, including silk and pad projections.
EXTENTS={'C0805':(81,39),'C0603':(61,34),'R0603':(58,30),'LED-SMD_L1.6-W0.8-R-RD':(73,34),
'SOP-8_L5.0-W4.0-P1.27-LS6.0-BL':(117,150),'SOT-223-3_L6.5-W3.4-P2.30-LS7.0-BR':(167,137)}
def one(name,folder):
    raw=folder/'after.epro2';tel=folder/'after.tel'
    data=docs(raw)
    pcb,=[d for (k,_),d in data.items() if k=='PCB']
    sch,=[d for (k,_),d in data.items() if k=='SCH_PAGE']
    nets=unique((p,net.strip().strip("'")) for line in tel.read_text().split('$NETS')[1].split('$SCHEDULE')[0].strip().splitlines()
                for net,pins in [line.split(';')] for p in pins.split())
    led=name=='555'
    if led:
        need(not items(pcb,'COMPONENT'),'expected empty PCB')
        w,h=32,22
    else:
        edge,=[a for _,a in items(pcb,'POLY') if a['layerId']==11]
        need(edge['path']==[0,-250,'L',900,-250,900,-850,0,-850,0,-250],'outline')
        w,h=mm(900),mm(600)
        lookup={i:props(pcb,i)['Designator'] for i,_ in items(pcb,'COMPONENT')}
        observed=unique((lookup[key[1]]+'.'+key[2],pad['padNet']) for i,pad in items(pcb,'PAD_NET') for key in [json.loads(i)])
        need(observed==nets,'PCB vs TEL')
    parts=[]
    for i,c in items(sch if led else pcb,'COMPONENT'):
        a=props(sch if led else pcb,i)
        ref=a.get('Designator')
        if not ref:continue
        device,=items(data['DEVICE',a['Device']],'META')
        lib=device[1]['attributes']
        uid=a.get('Footprint') or lib['Footprint']
        need(uid==lib['Footprint'],'footprint')
        fp=data['FOOTPRINT',uid]
        (_,meta),=items(fp,'META')
        title=meta['title']
        dx,dy=EXTENTS[title]
        pads=[]
        for _,pad in items(fp,'PAD'):
            sh=pad['defaultPad'];num=pad['num']
            need(sh['padType'] in ('OVAL','RECT') and pad['layerId']==1 and pad['padAngle']==0,'pad')
            need(abs(pad['centerX'])+sh['width']/2<=dx and abs(pad['centerY'])+sh['height']/2<=dy,'footprint envelope')
            pads.append(dict(id=num,net=nets[ref+'.'+num],x=mm(pad['centerX']),y=mm(pad['centerY']),w=mm(sh['width']),h=mm(sh['height']),oval=sh['padType']=='OVAL'))
        if led:
            x,y=dict(U1=(16,11),R1=(5,18),R2=(16,18),R3=(26,5),C1=(6,5),C2=(16,4),LED1=(28,16))[ref]
        else:
            need(c['angle']==0 and c['layerId']==1 and not c.get('locked'),'native pose')
            x,y=mm(c['x']),mm(c['y']+850)
        parts.append(dict(ref=ref,mpn=lib['Manufacturer Part'],supplier=lib['Supplier Part'],footprint=title,
          group=({'U1':'定时核心','R1':'定时','R2':'定时','C1':'定时','C2':'控制端','R3':'指示','LED1':'指示'} if led else {'U1':'稳压核心','C1':'输入滤波','C2':'输出滤波'})[ref],
          w=mm(2*dx),h=mm(2*dy),pads=sorted(pads,key=lambda p:p['id']),pose=dict(x=x,y=y,angle=0),
          locked=ref=='U1',**({'edge':'right'} if ref=='LED1' else {})))
    need(len(parts)==(7 if led else 3) and sum(len(p['pads']) for p in parts)==len(nets)==(20 if led else 8),'pin set')
    need(next(p['supplier'] for p in parts if p['ref']=='U1')=={'3V3':'C6186','1V8':'C80105','555':'C504549'}[name],str([(p['ref'],p['supplier']) for p in parts]))
    links=[['U1.5','C2.1'],['U1.6','C1.1'],['R3.1','U1.3']] if led else [['U1.3','C1.1'],['U1.4','C2.2']]
    need(all(nets[a]==nets[b] for a,b in links),'critical link crosses nets')
    return dict(name=name,width=w,height=h,source='SCH_TRIAL' if led else 'PCB_ARCHIVE',
       hashes=[hashlib.sha256(f.read_bytes()).hexdigest() for f in (raw,tel)],
       parts=sorted(parts,key=lambda p:p['ref']),links=links,keepouts=[])
if __name__=='__main__':
    need(len(sys.argv)==4,'expected three directories: 3V3 1V8 555')
    print(json.dumps([one(k,Path(f)) for k,f in zip(['3V3','1V8','555'],sys.argv[1:])],ensure_ascii=False,indent=2))
