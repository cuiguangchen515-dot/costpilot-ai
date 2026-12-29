"""Place functional groups on a BUS review sheet. Reconnect whole stubs by pin identity."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import core_tools as c
import quality as q
import bus_layout
from engineering import one,check

ZONES=[
 ('01   Supply and I2C input',120,180,{'J1':(240,310),'C1':(240,470)}),
 ('02   Temperature',500,180,{'U2':(620,310),'C2':(620,470)}),
 ('03   EEPROM',880,180,{'U3':(1000,310),'C3':(1000,470)}),
 ('04   GPIO expander',1260,180,{'U4':(1380,310),'C4':(1380,470)}),
 ('05   Pull-up resistors',120,625,{'R1':(240,765),'R2':(620,765),'R3':(1000,765)}),
 ('06   Output',1260,625,{'J2':(1380,765)})]

def anchors(doc):
    sheet=c.page(doc)
    parts={}
    pins={}
    wires={}
    labels={v['parentId']:v for _,v in c.items(sheet,'ATTR') if v['key']=='NET'}
    expected=c.pin_map(c.bridge.pcb_of(doc))
    for uid,v in c.items(sheet,'COMPONENT'):
        if v['partId'].startswith('default'):continue
        fields=c.children(sheet,uid)
        ref=fields['Designator']
        check(v['rotation']==0 and not v['isMirror'] and ref not in parts,'ORIENTATION')
        parts[ref]=(uid,v)
        lib=doc['SYMBOL',fields['Symbol']]
        for pid,p in c.items(lib,'PIN'):
            xy=(v['x']+p['x'],v['y']+p['y'])
            check(xy not in pins,'PIN_COLLISION')
            pins[xy]=(ref,ref+'.'+c.children(lib,pid)['Pin Number'])
    seen=set()
    ends=set()
    for _,seg in c.items(sheet,'LINE'):
        start=seg['startX'],seg['startY']
        end=seg['endX'],seg['endY']
        wid=seg['lineGroup']
        ref,key=pins[start]
        label=labels[wid]
        check(end==(label['x'],label['y']) and label['value']==expected[key] and label['valueVisible']
              and key not in seen and end not in pins and end not in ends and wid not in wires
              and start[1]==end[1] and abs(start[0]-end[0])==25,'STUB')
        seen.add(key)
        ends.add(end)
        wires[wid]=(ref,key,seg)
    check(seen==set(expected) and set(wires)==set(labels) and len(pins)==len(expected),'COVERAGE')
    return parts,wires

def place(doc):
    s=c.page(doc)
    parts,wires=anchors(doc)
    positions={ref:xy for *_,zone in ZONES for ref,xy in zone.items()}
    check(set(parts)==set(positions),'PROFILE')
    shifts={}
    preview=[]
    for ref,(uid,v) in parts.items():
        x,y=positions[ref]
        shifts[uid]=(x-v['x'],y-v['y'])
        preview.append(dict(ref=ref,old=[v['x'],v['y']],new=[x,y]))
        v.update(x=x,y=y)
    for wid,(ref,_,seg) in wires.items():
        dx,dy=shifts[wid]=shifts[parts[ref][0]]
        for end in ('start','end'):
            seg[end+'X']+=dx
            seg[end+'Y']+=dy
    for _,v in c.items(s,'ATTR'):
        if v['parentId'] in shifts:
            dx,dy=shifts[v['parentId']]
            if v['x'] is None or v['y'] is None:
                check(not v['valueVisible'] and not v['keyVisible'],'MISSING_POSITION')
                continue
            v['x']+=dx
            v['y']+=dy
            if v['valueVisible'] and v.get('value'):
                v['fontSize']=8 if v['key']=='Designator' else 6.5
    heading=one(v for _,v in c.items(s,'TEXT') if v['value'].startswith('01     I2C'))
    idx=max(int(i[2:]) for _,i,_ in s if i.startswith('ie') and i[2:].isdigit())+1
    z=max(v.get('zIndex',0) for _,_,v in s)+1
    for j,(name,x,y,_) in enumerate(ZONES):
        v=heading if not j else deepcopy(heading)
        v.update(value=name,x=x,y=y,fontSize=10)
        if j:
            v['zIndex']=z+j
            s.append(('TEXT','ie'+str(idx+j),v))
    after=anchors(doc)[1]
    check({i:t[:2] for i,t in wires.items()}=={i:t[:2] for i,t in after.items()},'WIRE_OWNER')
    return preview

def make(src,folder,suffix):
    key=src.stem.split('_')[1]
    check(key in ('BUS4','BUS6'),'PROFILE')
    title='CP14_'+key+'_'+suffix
    with TemporaryDirectory() as tmp:
        corrected,edits,layout=bus_layout.make(src,tmp,title,int(key[-1]))
        base=c.docs(corrected)
        doc=deepcopy(base)
        positions=place(doc)
        out=Path(folder)/(title+'.epro2')
        c.bridge.encode(corrected,doc,out)
        read=c.docs(out)
        check(read==doc,'READBACK')
        check(all(read[k]==v for k,v in base.items() if k[0]!='SCH_PAGE'),'UNRELATED_DRIFT')
        _,wires=anchors(read)
        c.audit(out,c.pin_map(c.bridge.pcb_of(c.docs(src))))
        grade=q.evaluate(read)
        check(not grade['issues'] and grade['decision']=='GEOMETRY_OK','ZONES_GEOMETRY')
        return out,edits,dict(layout=layout,zones=dict(positions=positions,pins=len(wires),
                    groups=[dict(label=n,refs=list(parts)) for n,x,y,parts in ZONES],
                    pcb='BUS_LAYOUT',nativeDRC='NOT_RUN'))
