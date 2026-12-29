"""Build read-only acquisition variants from a server-owned ADC or NODE snapshot."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import core_tools as c
import engineering as e
import quality
import channels14 as channels
import optimize12
import zones14
import materials99
from engineering import check, one


def canonical_pins(doc):
    # Native files sometimes serialize integer mil anchors as 175.00000000000003.
    sheet = c.page(doc)
    for kind, fields in [('COMPONENT','x y'), ('ATTR','x y'), ('LINE','startX endX startY endY')]:
        for _, obj in c.items(sheet,kind):
            for field in fields.split():
                if obj.get(field) is not None:
                    obj[field] = round(obj[field], 6)
    return zones14.anchors(doc)


def plan(family):
    if family == 'NODE':
        xy = dict(J1=(135,220),U2=(425,220),U3=(720,220),U4=(1015,220),J2=(1390,228),
                  C1=(135,316),C2=(425,316),C3=(720,316),C4=(1015,316),
                  R1=(425,395),R2=(720,395),R3=(1015,395),
                  J3=(170,572),U1=(450,572),R5=(705,521),D1=(705,605),
                  R4=(170,708),C5=(450,708),J4=(705,708),
                  U5=(1000,565),C6=(850,710),C7=(1025,710),R6=(1195,710),
                  J5=(1280,565),J6=(1500,565),J7=(1420,710))
        headings = [('01   Power and I2C peripherals',80,140),
                    ('02   Programming and control',80,459),
                    ('03   SPI acquisition',850,459),
                    ('04   Analog inputs',80,781)]
        rows = (838,938)
    else:
        xy = dict(J1=(210,326),C1=(210,492),U5=(735,326),R6=(980,326),
                  C6=(635,492),C7=(836,492),J5=(1220,326),J6=(1475,326),J7=(1350,492))
        headings = [('01   SPI input and supply',80,181),('02   MCP3008 and reference',566,181),
                    ('03   Analog connectors',1165,181),('04   Analog inputs',80,594)]
        rows = (690,885)
    for i in range(8):
        x,y = 157+376*(i%4),rows[i//4]
        xy['R'+str(i+10)] = x,y
        xy['C'+str(i+10)] = x+178,y
        headings.append((f'CH{i}   /   A{i}', x+55, y-(35 if family=='NODE' else 55)))
    return xy,headings


def arrange(doc,family):
    parts,wires = canonical_pins(doc)
    sheet = c.page(doc)
    xy,headings = plan(family)
    check(set(parts)==set(xy),'LAYOUT_PROFILE')
    # V0 and edited main sheets are already arranged. Never shift their labels twice.
    texts = [v for _,v in c.items(sheet,'TEXT')]
    if any(v['value']==headings[4][0] for v in texts):
        check(all((v['x'],v['y'])==xy[ref] for ref,(_,v) in parts.items()),'LAYOUT_POSITION')
        for index,(caption,x,y) in enumerate(headings):
            item=one(v for v in texts if (v['x'],v['y'])==(x,y))
            check(item['value']==caption or (index==3 and item['value'].startswith(caption+'   /   ')),
                  'LAYOUT_HEADING')
        return dict(groups=[v[0] for v in headings[:4]],pins=len(wires),designatorSize=9,
                    netSize=7.5,positions=xy)
    shifts = {}
    for ref,(uid,v) in parts.items():
        x,y = xy[ref]
        shifts[uid] = (x-v['x'],y-v['y'])
        v.update(x=x,y=y)
    for wid,(ref,_,line) in wires.items():
        dx,dy = shifts[wid] = shifts[parts[ref][0]]
        for end in ('start','end'):
            line[end+'X'] += dx
            line[end+'Y'] += dy
    for _,v in c.items(sheet,'ATTR'):
        if v['parentId'] not in shifts:
            continue
        if v['x'] is None or v['y'] is None:
            check(not v['valueVisible'] and not v['keyVisible'],'INVISIBLE')
            continue
        dx,dy = shifts[v['parentId']]
        v['x'] += dx
        v['y'] += dy
        if v['valueVisible'] and v.get('value'):
            v['fontSize'] = {'Designator':9,'NET':7.5,'Nominal':7}.get(v['key'],7.5)
            if v['key']=='Nominal':
                v['y'] += 3
    titles = [v for _,v in c.items(sheet,'TEXT') if v['value'][:2].isdigit()]
    check(len(titles)==(4 if family=='NODE' else 2),'PROFILE_TITLES')
    idx = max(int(i[2:]) for _,i,_ in sheet if i.startswith('ie') and i[2:].isdigit())+1
    z = max(v.get('zIndex',0) for _,_,v in sheet)+1
    for j,(caption,x,y) in enumerate(headings):
        if j<len(titles):
            obj=titles[j]
        else:
            obj=deepcopy(titles[0])
            obj['zIndex']=z+j
            sheet.append(('TEXT','ie'+str(idx+j),obj))
        obj.update(value=caption,x=x,y=y,fontSize=12 if j<4 else 9)
    after=zones14.anchors(doc)[1]
    check({i:t[:2] for i,t in wires.items()}=={i:t[:2] for i,t in after.items()},'PIN_OWNER')
    return dict(groups=[v[0] for v in headings[:4]],pins=len(after),designatorSize=9,
                netSize=7.5,positions=xy)


def organize_main(doc,family):
    original=deepcopy(c.bridge.pcb_of(doc))
    pins=c.pin_map(original)
    info=arrange(doc,family)
    moves=optimize12.clear_labels(doc)
    check(info['pins']==len(pins),'MAIN_PINS')
    check(c.pin_map(c.bridge.pcb_of(doc))==pins,'MAIN_NETS')
    restored=deepcopy(c.bridge.pcb_of(doc))
    attrs=dict(c.items(restored,'ATTR'))
    for move in moves:
        obj=attrs[move['id']]
        check(obj['key']=='Designator' and obj['value']==move['ref'],'MAIN_SILK')
        obj['x'],obj['y'],obj['angle']=move['old']
    check(restored==original,'MAIN_COPPER')
    g=quality.evaluate(doc)
    check(g['decision']=='GEOMETRY_OK' and not g['issues'],'MAIN_GEOMETRY')


def make(src,folder,family,layers,target,suffix):
    check(family in ('ADC','NODE') and target in (family,'NODE') and layers in (4,6),'FAMILY')
    before=c.docs(src)
    bank=channels.bank(before)
    rows=channels.filters(before)
    title='CP18_'+target+str(layers)+'_'+suffix
    params=one(p for p in c.CATALOG[target] if p['layers']==layers)
    check(c.validate(params)['status']=='VALID','TEMPLATE')
    with TemporaryDirectory() as td:
        base=src
        if family!=target:
            base=Path(td)/(title+'.epro2')
            c._materialize(params,base)
        original=c.docs(base)
        pins=c.pin_map(c.bridge.pcb_of(original))
        doc=deepcopy(original)
        channels.bank(doc)
        for row in rows:
            ref=row['ref']
            part=e.triple(e.slot(before,ref)[0])
            check(part in bank.values(),'UNSUPPORTED_PART')
            if e.triple(e.slot(doc,ref)[0])!=part:
                e.amend(doc,ref,part,title)
        for (kind,_),records in doc.items():
            if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
                one(obj for _,obj in c.items(records,'META'))['title']=title
        check(c.sync_new_frame(doc,title),'FRAME')
        sheet=arrange(doc,target)
        moves=optimize12.clear_labels(doc)
        # Copper, vias, rules and footprint positions must match the target template.
        pcb=deepcopy(c.bridge.pcb_of(doc))
        attrs=dict(c.items(pcb,'ATTR'))
        for move in moves:
            obj=attrs[move['id']]
            check(obj['key']=='Designator' and obj['value']==move['ref'],'SILK')
            obj['x'],obj['y'],obj['angle']=move['old']
        def copper(board):
            return [r for r in board if r[0] not in ('ATTR','META')]
        check(copper(pcb)==copper(c.bridge.pcb_of(original)),'COPPER_DRIFT')
        out=Path(folder)/(title+'.epro2')
        check(not out.exists(),'EXISTS')
        c.bridge.encode(base,doc,out)
        read=c.docs(out)
        check(read==doc and channels.filters(read)==rows,'CHANNEL_DRIFT')
        for row in rows:
            ref=row['ref']
            check(e.triple(e.slot(read,ref)[0])==e.triple(e.slot(before,ref)[0]),'VALUE_DRIFT')
        if family==target:
            check(pcb==[r if r[0]!='META' else (r[0],r[1],dict(r[2],title=title))
                        for r in c.bridge.pcb_of(original)],'PCB_DRIFT')
        check(len(zones14.anchors(read)[1])==len(pins),'WIRE_COUNT')
        counts=c.audit(out,pins)
        grade=quality.evaluate(read)
        check(not grade['issues'] and grade['decision']=='GEOMETRY_OK','GEOMETRY '+str(grade['issues'][:2]))
        return out,moves,dict(study=dict(target=target,sourceFamily=family,params=params,
            filters=rows,sheet=sheet,counts=counts,materials=materials99.inspect(read,target)['rows'],
            mode='RELAYOUT' if family==target else 'NEW_NODE_WITH_FILTERS',requiresRepour=True,
            verifiedSavingsCNY=None,release=False))
