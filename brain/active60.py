"""CP60: bounded 5 V signal board with an independent LED control input."""
from copy import deepcopy
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import base64,hashlib,json,io,zipfile
import mixed31 as m
import quality,connector35
from core_tools import check,result,items
from providers import strict
from supply38 import digest

c,b=m.c,m.b
WIDTH,HEIGHT=58,45
AMP=Path(__file__).with_name('templates')/'CP73_AMP_NATIVE.epro2'
PARAMS={'标准增益两倍':'G2','增益改成两倍':'G2','增益改成三倍':'G3'}
# ref, native seed, schematic anchor, PCB position in mm, nets in physical pin order
PARTS=[
 ('J1','J1',130,150,4.5,7.27,'VIN5 GND'),
 ('C1','C21',270,170,10,6.775,'VIN5 GND'),
 ('U1','U1',410,140,14,6,'GND V33 VIN5'),
 ('C2','C21',570,170,18,5.825,'V33 GND'),
 ('R1','R11',760,140,26,5.05,'V33 PLED'),
 ('D1','D31',900,170,31,5.8375,'GND PLED'),
 ('J2','J1',130,310,4.5,20.22,'AIN GND'),
 ('R2','R11',300,300,13,18.95,'AIN LP'),
 ('C3','C21',390,330,18,19.725,'LP GND'),
 ('U2','U1',530,320,25,18,'AMP GND LP FB V33'),
 ('C4','C21',1030,180,30,16.275,'V33 GND'),
 ('R3','R11',530,400,34,18.95,'FB AMP'),
 ('R4','R11',360,400,30,23,'GND FB'),
 ('R5','R11',800,320,41,18.95,'AMP AOUT'),
 ('J3','J2',1030,330,52,20.22,'AOUT GND'),
 ('J4','J1',130,510,4.5,30.32,'CTRL GND'),
 ('R6','R11',310,500,14,29.05,'CTRL GATE'),
 ('R7','R13',420,530,22,29.875,'GATE GND'),
 ('Q1','U1',600,510,31,30,'GATE GND SW'),
 ('D2','D31',930,470,41,29.2125,'SW SLED'),
 ('R8','R11',810,440,46,28.425,'V33 SLED'),
 ('J5','J1',130,640,4.5,39.27,'BIN GND'),
 ('R9','R11',300,630,23,38,'BIN BOUT'),
 ('C5','C21',410,660,33,38.775,'BOUT GND'),
 ('J6','J2',600,640,52,39.27,'BOUT GND')]
ACTIVE={
 'U1':[(-60,20,'GND'),(60,0,'OUT'),(-60,0,'IN')],
 'U2':[(60,0,'OUT'),(60,20,'V-'),(-60,-20,'IN+'),(-60,20,'IN-'),(60,-20,'V+')],
 'Q1':[(-60,-10,'G'),(-60,10,'S'),(60,-10,'D')]}
def contract():
    return {ref+'.'+str(i):v for ref,*_,nets in PARTS for i,v in enumerate(nets.split(),1)}

def bom(ref,variant):
    if ref=='U1':return ('ME6206','ME6206A33M3G','C35259')
    if ref=='U2':return ('SGM321B','SGM321BYN5/TR','C5152062')
    if ref=='Q1':return ('CJ2302','CJ2302','C2910175')
    if ref[0]=='J':return ('1x02','DZ254S-11-02-48','C5160785')
    if ref[0]=='D':return m.PARTS['D']
    if ref in ('C3','C5'):return m.PARTS['C']
    if ref[0]=='C':
        return ('100n','0603B104K160NT','C2846678') if ref=='C4' else ('1u','0603B105K160NT','C93816')
    if ref in ('R1','R5','R6','R8'):return '1k','RS-03K1001FT','C115325'
    if ref=='R3' and variant=='G3':return '20k','RS-03K2002FT','C136589'
    return m.PARTS['F']

def active_symbol(sym,fp,ref):
    pins=ACTIVE[ref]
    ids={k:int(c.children(sym,k)['Pin Number']) for k,v in items(sym,'PIN')}
    removed={k for k,v in ids.items() if v>len(pins)}
    sym[:]=[(t,i,v) for t,i,v in sym if i not in removed and v.get('parentId') not in removed]
    for k,p in items(sym,'PIN'):
        x,y,label=pins[ids[k]-1]
        p.update(x=x,y=y,rotation=0 if x<0 else 180)
        for _,a in items(sym,'ATTR'):
            if a['parentId']!=k:continue
            if a['key']=='Pin Name':
                a.update(x=-41 if x<0 else 41,y=y,value=label,fontSize=7,
                         align='LEFT_MIDDLE' if x<0 else 'RIGHT_MIDDLE',valueVisible=True)
            elif a['key']=='Pin Number':
                a.update(x=-53 if x<0 else 53,y=y-5,fontSize=6,align='CENTER_MIDDLE',valueVisible=True)
    if len(pins)==3:
        fp[:]=[(t,i,v) for t,i,v in fp if t!='PAD' or int(v['num'])<=3]
        for k,p in items(fp,'PAD'):
            if p['num']=='2':p.update(centerY=-b.mil(.95))
            if p['num']=='3':p.update(centerX=b.mil(1.1375),centerY=0)
        items(fp,'META')[0][1]['title']='CP60_SOT23_3'

def compose(variant):
    check(variant in ('G2','G3'),'GAIN')
    def adapt(sym,fp,ref):
        active_symbol(sym,fp,ref)
        return b.digest('CP60_sot'+str(len(ACTIVE[ref]))),'CostPilot:S60_SOT'+str(len(ACTIVE[ref]))
    return assemble(variant,'CP60_SIGNAL_R1_'+variant,'Signal / 5V / '+variant,'S60',PARTS,contract(),
                    ACTIVE,AMP,adapt,bom,{'U1':180,'R8':180,'C4':90},WIDTH,HEIGHT,schematic,route)


def assemble(variant,title,caption,revision,parts,nets_by_pin,active,template,adapt,lookup,angles,
             width,height,draw,tracks,*,symbol_offset=43,silk_offsets=None):
    """Build linked native records for fixed boards. Pin mapping is checked on readback."""
    src=m.compose(dict(lanes='VFL',family='F',limit='C286581',header=m.header40.CODE))
    amp=c.docs(template)
    doc=deepcopy(src)
    page,pcb=c.page(doc),c.bridge.pcb_of(doc)
    old,board=c.page(src),c.bridge.pcb_of(src)
    page[:]=[(t,i,v) for t,i,v in page if t in ('CANVAS','META') or i=='ie0' or v.get('parentId')=='ie0']
    pcb[:]=[(t,i,v) for t,i,v in pcb if t not in ('COMPONENT','ATTR','PAD_NET','LINE','NET','VIA','POUR','POLY','POURED')]
    for (kind,_),rec in doc.items():
        if kind in ('BOARD','PCB','SCH','SCH_PAGE'):items(rec,'META')[0][1]['title']=title
    sheet,sym,dev=b.rc_sheet.frame(doc)
    for k,v in [('Title',caption),('Rev',revision),('File',title)]:
        sheet[k]['value']=sym[k]['value']=v
        dev[k]=' '+v
    def add(group,t,v):
        idx=len(group)+300
        if 'zIndex' in v:v['zIndex']=idx
        i='ie'+str(idx)
        group.append((t,i,v))
        return i
    for net in sorted(set(nets_by_pin.values())):
        pcb.append(('NET',json.dumps(['NET',net],separators=(',',':')),deepcopy(items(board,'NET')[0][1])))
    for seq,(ref,seed,x,y,u,v,nets) in enumerate(parts,2):
        lib=amp if ref in active else src
        sch,pc=c.page(lib),c.bridge.pcb_of(lib)
        ss=next(k for k,_ in items(sch,'COMPONENT') if c.children(sch,k).get('Designator')==seed)
        pp=next(k for k,_ in items(pc,'COMPONENT') if c.children(pc,k).get('Designator')==seed)
        a=c.children(sch,ss)
        dev=deepcopy(lib['DEVICE',a['Device']])
        sym=deepcopy(lib['SYMBOL',a['Symbol']])
        meta=items(dev,'META')[0][1]
        prop=meta['attributes']
        fp=deepcopy(lib['FOOTPRINT',prop['Footprint']])
        val,model,code=lookup(ref,variant)
        name='CP'+revision[1:]+'_'+ref+'_'+val
        did,sid,uid=[b.digest(tag+name) for tag in ('dev','sym','uid')]
        if ref in active:
            fid,origin=adapt(sym,fp,ref)
            prop['Footprint']=fid
            prop['Origin Footprint']=origin
            doc['FOOTPRINT',fid]=fp
        meta['title']=items(sym,'META')[0][1]['title']=name
        prop.update(Symbol=sid,Name=name,Nominal=val,Value=model,Supplier=code,Designator=ref[0]+'?')
        for _,a in items(sym,'ATTR'):
            if a['key'] in ('Name','Designator','Value'):a['value']=prop[a['key']]
        doc['SYMBOL',sid]=sym
        doc['DEVICE',did]=dev
        fields=dict(prop,Device=did,Designator=ref)
        fields['Unique ID']=uid
        inst=dict(dict(items(sch,'COMPONENT'))[ss],x=x,y=y,attrs={'Unique ID':uid})
        si=add(page,'COMPONENT',inst)
        for _,a in items(sch,'ATTR'):
            if a['parentId']!=ss:continue
            key=a['key']
            q=dict(a,parentId=si,value=None if key=='Footprint' else fields[key])
            if q.get('x') is not None:q.update(x=x,y=y)
            if key in ('Designator','Nominal'):
                dy=1 if key=='Nominal' else -1
                dist=symbol_offset if ref in active else 43 if ref[0]=='J' else 20
                if seed in ('C21','R13','D31'):q.update(x=x+30,y=y+dy*10)
                else:q.update(x=x,y=y+dist*dy)
                q.update(fontSize=11,align='CENTER_MIDDLE',valueVisible=True)
            add(page,'ATTR',q)
        placed=dict(dict(items(pc,'COMPONENT'))[pp],x=b.mil(u),y=b.mil(-v),attrs={'Unique ID':uid,'Channel ID':'$1ie'+str(seq)})
        if ref in angles:placed['angle']=angles[ref]
        pi=add(pcb,'COMPONENT',placed)
        for _,a in items(pc,'ATTR'):
            if a['parentId']!=pp:continue
            key=a['key']
            q=dict(a,parentId=pi,value=fields[key])
            if key not in ('Device','Footprint'):q.update(x=placed['x'],y=placed['y'])
            if key=='Designator':
                off=3.65 if ref[0]=='J' else 2.65 if ref in active or seed in ('C21','R13','D31') else 1.7
                off=(silk_offsets or {}).get(ref,off)
                q.update(y=b.mil(-v+off),angle=0,fontSize=b.mil(.85),valueVisible=True)
            add(pcb,'ATTR',q)
        for pid,pad in items(fp,'PAD'):
            num=pad['num']
            key=json.dumps(['PAD_NET',pi,num,pid],separators=(',',':'))
            pcb.append(('PAD_NET',key,dict(items(board,'PAD_NET')[0][1],padNet=nets.split()[int(num)-1])))
    def outline(offset):
        a,x,y=map(b.mil,[offset,width-offset,height-offset])
        return [a,-a,'L',x,-a,x,-y,a,-y,a,-a]
    # Never carry over selectors that still reference template pour IDs.
    fills=[add(pcb,'POUR',dict(v,path=[outline(.5)])) for _,v in items(board,'POUR')]
    add(pcb,'POLY',dict(items(board,'POLY')[0][1],path=outline(0)))
    draw(page,old,add,variant)
    tracks(pcb,board,add)
    pcb[:]=[row for row in pcb if row[0]!='RULE_SELECTOR']
    for pid in fills:
        key=json.dumps(['RULE_SELECTOR',['POUR',pid]],separators=(',',':'))
        pcb.append(('RULE_SELECTOR',key,dict(ruleOrder=2,ruleKeyValue={'COPPER':'copper0'},
                                             copperValue=None,innerPlaneValue=None)))
    used={c.children(page,i)['Device'] for i,_ in items(page,'COMPONENT')}
    symbols={c.children(page,i)['Symbol'] for i,_ in items(page,'COMPONENT')}
    footprints={a['Footprint'] for _,a in c.attrs(pcb).values()}
    for key in list(doc):
        kind,idx=key
        if idx not in {'DEVICE':used,'SYMBOL':symbols,'FOOTPRINT':footprints}.get(kind,{idx}):
            del doc[key]
    return {k:doc[k] for kind in dict.fromkeys(k[0] for k in doc) for k in doc if k[0]==kind}

def schematic(page,old,add,variant):
    def text(x,y,label,size=12):
        add(page,'TEXT',dict(items(old,'TEXT')[0][1],x=x,y=y,value=label,fontSize=size))
    text(75,76,'COSTPILOT   /   SIGNAL    '+variant+'    /    S60',16)
    text(610,76,'5V IN     /     3V3 LOGIC     /     HIGH Z OUTPUTS')
    text(215,102,'01   POWER')
    text(76,260,'02   FILTER + GAIN   x'+variant[1])
    text(218,448,'03   LED CONTROL')
    text(223,600,'04   PASSIVE FILTER')
    tag=next(v for _,v in items(old,'ATTR') if v['key']=='NET')
    def wire(net,pos,*paths):
        group=add(page,'WIRE',dict(items(old,'WIRE')[0][1]))
        for path in paths:
            for (x,y),(u,v) in zip(path,path[1:]):
                add(page,'LINE',dict(items(old,'LINE')[0][1],lineGroup=group,startX=x,startY=y,endX=u,endY=v))
        add(page,'ATTR',dict(tag,parentId=group,value=net,x=pos[0],y=pos[1],fontSize=10))
    wire('VIN5',(223,127),[(190,140),(270,140),(350,140)])
    wire('V33',(650,128),[(470,140),(570,140),(730,140)])
    wire('PLED',(842,128),[(790,140),(900,140)])
    wire('GND',(660,224),[(190,160),(220,160),(220,210),(270,210),(320,210),(570,210),(900,210),(900,200)],
         [(270,200),(270,210)],[(350,160),(320,160),(320,210)],[(570,200),(570,210)])
    wire('AIN',(230,288),[(190,300),(270,300)])
    wire('LP',(427,288),[(330,300),(390,300),(470,300)])
    wire('GND',(246,364),[(190,320),(220,320),(220,350),(270,350)])
    wire('GND',(412,374),[(390,360),(390,370)])
    wire('V33',(647,286),[(590,300),(660,300)])
    wire('GND',(628,370),[(590,340),(630,340),(630,350)])
    wire('FB',(481,388),[(390,400),(450,400),(500,400)],[(470,340),(450,340),(450,400)])
    wire('GND',(279,400),[(300,400),(330,400)])
    wire('AMP',(727,308),[(590,320),(680,320),(770,320)],[(560,400),(680,400),(680,320)])
    wire('AOUT',(895,308),[(830,320),(970,320)])
    wire('GND',(908,355),[(970,340),(900,340)])
    wire('V33',(993,128),[(1030,150),(1030,130)])
    wire('GND',(992,231),[(1030,210),(1030,230)])
    wire('CTRL',(237,488),[(190,500),(280,500)])
    wire('GATE',(479,488),[(340,500),(420,500),(540,500)])
    wire('GND',(330,556),[(190,520),(220,520),(220,570),(420,570),(510,570),(510,520),(540,520)],[(420,560),(420,570)])
    wire('SW',(776,487),[(660,500),(930,500)])
    wire('V33',(734,427),[(710,440),(780,440)])
    wire('SLED',(880,427),[(840,440),(930,440)])
    wire('BIN',(234,618),[(190,630),(270,630)])
    wire('BOUT',(470,618),[(330,630),(410,630),(540,630)])
    wire('GND',(282,695),[(190,650),(220,650),(220,710),(410,710),(510,710),(510,650),(540,650)],[(410,690),(410,710)])

def route(pcb,board,add):
    def line(net,*pts,layer=1):
        for (x,y),(u,v) in zip(pts,pts[1:]):
            add(pcb,'LINE',dict(items(board,'LINE')[0][1],layerId=layer,netName=net,startX=b.mil(x),
                startY=b.mil(-y),endX=b.mil(u),endY=b.mil(-v),width=b.mil(.32 if net in ('GND','VIN5','V33') else .24)))
    def via(net,x,y):
        add(pcb,'VIA',dict(items(board,'VIA')[0][1],netName=net,centerX=b.mil(x),centerY=b.mil(-y),
                           holeDiameter=b.mil(.52),viaDiameter=b.mil(.86)))
    line('VIN5',(3.05,6),(10,6),(12.8625,6))
    line('V33',(15.1375,5.05),(18,5.05),(21,5.05),(25.175,5.05))
    line('PLED',(26.825,5.05),(31,5.05))
    line('V33',(21,5.05),(21,9.5),(28,9.5),(56.4,9.5),(56.4,28.425),(46.825,28.425))
    line('V33',(26.1375,17.05),(28,17.05),(30,17.05))
    line('V33',(28,17.05),(28,9.5))
    line('AIN',(3.05,18.95),(12.175,18.95))
    line('LP',(13.825,18.95),(18,18.95),(23.8625,18.95))
    line('FB',(26.1375,18.95),(30.825,18.95),(33.175,18.95))
    line('FB',(30.825,18.95),(30.825,23))
    line('AMP',(23.8625,17.05),(21,17.05),(21,14))
    via('AMP',21,14)
    line('AMP',(21,14),(36,14),layer=2)
    via('AMP',36,14)
    line('AMP',(36,14),(36,18.95))
    line('AMP',(34.825,18.95),(36,18.95),(40.175,18.95))
    line('AOUT',(41.825,18.95),(50.55,18.95))
    line('CTRL',(3.05,29.05),(13.175,29.05))
    line('GATE',(14.825,29.05),(22,29.05),(29.8625,29.05))
    line('SW',(32.1375,30),(41,30))
    line('SLED',(41,28.425),(45.175,28.425))
    line('BIN',(3.05,38),(22.175,38))
    line('BOUT',(23.825,38),(33,38),(50.55,38))
    rows=defaultdict(list)
    def g(x,y,u,v,rail):
        line('GND',(x,y),(u,v))
        via('GND',u,v)
        line('GND',(u,v),(u,rail),layer=2)
        rows[rail].append(u)
    g(5.95,8.54,5.95,10.25,11.5)
    g(10,7.55,10,9,11.5)
    g(15.1375,6.95,15.1375,8.4,11.5)
    g(18,6.6,18,8.1,11.5)
    g(31,6.625,31,8.1,11.5)
    g(5.95,21.49,5.95,23.2,25.5)
    g(18,20.5,18,22,25.5)
    g(23.8625,18,21.55,18,25.5)
    g(30,15.5,32,15.5,25.5)
    g(29.175,23,27,23,25.5)
    g(53.45,21.49,53.45,23.2,25.5)
    g(5.95,31.59,5.95,33.3,35)
    g(22,30.7,22,32.3,35)
    g(29.8625,30.95,29.8625,32.55,35)
    g(5.95,40.54,5.95,42,43.4)
    g(33,39.55,33,41.1,43.4)
    g(53.45,40.54,53.45,42,43.4)
    for rail,xs in rows.items():
        line('GND',*[(x,rail) for x in [2]+sorted(xs)],layer=2)
    line('GND',*[(2,y) for y in sorted(rows)],layer=2)

def audit_links(doc,variant):
    return audit_board(doc,variant,contract(),ACTIVE,bom,WIDTH,HEIGHT,19)


def audit_board(doc,variant,expected,active,lookup,width,height,via_count,*,layers=(1,2)):
    from itertools import combinations
    sch,pcb=c.page(doc),c.bridge.pcb_of(doc)
    check(c.pin_map(pcb)==expected,'PAD_MAP')
    def link(graph,a,b):
        graph[a].add(b)
        graph[b].add(a)
    def reach(graph,terminals):
        seen=set()
        todo=[terminals[0]]
        while todo:
            node=todo.pop()
            if node not in seen:
                seen.add(node)
                todo.extend(graph.get(node,()))
        check(set(graph)==seen and set(terminals)<=seen,'OPEN')
    groups=defaultdict(lambda:defaultdict(set))
    copper=defaultdict(lambda:defaultdict(set))
    lands=defaultdict(list)
    refs={}
    page_pins={}
    boxes=[]
    def point(l,x,y):
        return l,round(.0254*x,4),round(.0254*y,4)
    def rect(layer,net,x,y,u,v,w,h):
        box=(min(x,u)-w/2,min(y,v)-h/2,max(x,u)+w/2,max(y,v)+h/2)
        if layer:check(box[0]>.4 and box[2]<width-.4 and box[1]>-height+.4 and box[3]<-.4,'EDGE')
        boxes.append((layer,net,box))
    for i,inst in items(sch,'COMPONENT'):
        a=c.children(sch,i)
        ref=a.get('Designator')
        if not ref:continue
        check(ref not in refs,'DUP_REF')
        refs[ref]=a
        sym=doc['SYMBOL',a['Symbol']]
        for k,p in items(sym,'PIN'):
            pin=c.children(sym,k)
            key=ref+'.'+pin['Pin Number']
            if ref in active:check(pin['Pin Name']==active[ref][int(pin['Pin Number'])-1][2],'PIN_ID')
            page_pins[key]=(inst['x']+p['x'],inst['y']+p['y'])
    check(set(page_pins)==set(expected) and len(set(page_pins.values()))==len(expected),'SCH_PINS')
    for i,v in items(sch,'LINE'):
        group=v['lineGroup']
        net=c.children(sch,group)['NET']
        a=(v['startX'],v['startY'])
        z=(v['endX'],v['endY'])
        check((a[0]==z[0])!=(a[1]==z[1]),'SCH_AXIS')
        link(groups[group],a,z)
        rect(0,net,*a,*z,1,1)
    seen=set()
    for k,g in groups.items():
        net=c.children(sch,k)['NET']
        pins=[pin for pin,p in page_pins.items() if p in g]
        check(pins and all(expected[t]==net and t not in seen for t in pins),'SCH_NET '+net)
        seen.update(pins)
        reach(g,[page_pins[t] for t in pins])
    check(seen==set(expected),'MISSING_PIN')
    for ref,(part,attrs) in c.attrs(pcb).items():
        props=items(doc['DEVICE',attrs['Device']],'META')[0][1]['attributes']
        for a in [props,refs[ref],dict({'Value':props['Value']},**attrs)]:
            check(tuple(a[k] for k in ('Nominal','Value','Supplier'))==lookup(ref,variant),'BOM '+ref)
        check(props['Footprint']==attrs['Footprint'] and props['Symbol']==refs[ref]['Symbol'],'LIB')
        for _,p in items(doc['FOOTPRINT',attrs['Footprint']],'PAD'):
            key=ref+'.'+p['num']
            pt=point(1,*quality.shift(part,p['centerX'],p['centerY']))
            lands[expected[key]].append(pt)
            w,h=[p['defaultPad'][k]*.0254 for k in ('width','height')]
            if part['angle']%180:w,h=h,w
            rect(1,expected[key],*pt[1:],*pt[1:],w,h)
    for _,l in items(pcb,'LINE'):
        net,layer=l['netName'],l['layerId']
        a=point(layer,l['startX'],l['startY'])
        z=point(layer,l['endX'],l['endY'])
        check(layer in layers and ((a[1]==z[1])!=(a[2]==z[2])) and l['width']*.0254>=.2,'TRACK')
        link(copper[net],a,z)
        rect(layer,net,*a[1:],*z[1:],l['width']*.0254,l['width']*.0254)
    # CP73 templates store the inner and annular radii in mil. Check both
    # against actual embedded rules before building the connectivity graph.
    rule,=[v['ruleContext'] for k,v in items(pcb,'RULE') if json.loads(k)[1:]==['RADIUS','viaSize']]
    pours=items(pcb,'POUR')
    selectors=items(pcb,'RULE_SELECTOR')
    check(len(pours)==len(selectors)==len(layers) and
          {k for k,v in selectors if v['ruleKeyValue']=={'COPPER':'copper0'}}==
          {json.dumps(['RULE_SELECTOR',['POUR',pid]],separators=(',',':')) for pid,_ in pours},'POUR_BINDING')
    check(len(items(pcb,'VIA'))==via_count,'VIA_COUNT')
    for _,v in items(pcb,'VIA'):
        hole,outer=v['holeDiameter'],v['viaDiameter']
        check(2*rule['minInner']<=hole<=2*rule['maxInner'] and
              2*rule['minRadius']<=outer-hole<=2*rule['maxRadius'],'VIA_RULE')
        _,x,y=point(1,v['centerX'],v['centerY'])
        net=v['netName']
        for other in layers[1:]:link(copper[net],(1,x,y),(other,x,y))
        for layer in layers:rect(layer,net,x,y,x,y,v['viaDiameter']*.0254,v['viaDiameter']*.0254)
    check(sum(len(v) for v in lands.values())==len(expected) and set(copper)==set(lands),'LANDS')
    for net,pins in lands.items():
        check(set(pins)<=set(copper[net]),'ENDPOINT '+net+' '+str(set(pins)-set(copper[net])))
        reach(copper[net],pins)
    gap=100
    for (l,n,a),(k,t,z) in combinations(boxes,2):
        if l!=k or n==t:continue
        dist=max(z[0]-a[2],a[0]-z[2],z[1]-a[3],a[1]-z[3])
        check(dist>=(.18 if l else 0),'GAP '+str((l,n,t,dist,a,z)))
        if l:gap=min(gap,dist)
    return dict(pinCount=len(seen),connected=len(lands),minBoxGapMM=round(gap,4))

def pad_rows(doc):
    pcb=c.bridge.pcb_of(doc)
    pins=c.pin_map(pcb)
    for ref,(part,attrs) in c.attrs(pcb).items():
        for _,pad in items(doc['FOOTPRINT',attrs['Footprint']],'PAD'):
            x,y=quality.shift(part,pad['centerX'],pad['centerY'])
            w,h=[pad['defaultPad'][k]*.0254 for k in ('width','height')]
            if part['angle']%180:w,h=h,w
            name=ref+'.'+pad['num']
            yield [name,pins[name],round(x*.0254,4),round(-y*.0254,4),round(w,4),round(h,4)]


def generate(variant,boards):
    return build(variant,boards,'CP60_SIGNAL_R1_',compose,contract(),audit_links,'S60','SIGNAL / '+variant,PARTS,bom)


def build(variant,boards,prefix,make,expected,audit,revision,caption,parts,lookup):
    import studio,market32
    check(type(boards) is int and 1<=boards<=10000,'COUNT')
    with TemporaryDirectory() as root:
        file=Path(root)/(prefix+variant+'.epro2')
        b.encode(make(variant),file)
        doc=c.docs(file)
        counts=c.audit(file,expected)
        proof=audit(doc,variant)
        proof['labels']=b.check_labels(doc)
        frame=dict(b.native_frame(doc),revision=revision,caption=caption)
        issues=[]
        layout=quality.board_checks(doc,issues)
        check(not issues,'SILK')
        geom=studio.geometry(file)
        geom['silks']=b.native25.silk_positions(doc)
        geom['pads']=list(pad_rows(doc))
        diagram=dict(b.sheet18.view(doc,inspect=True),frame=frame)
        check({x[0]:x[1] for x in diagram['terminals']}==expected and
              {x[0]:x[1] for x in geom['pads']}==expected and
              set(diagram['wireNets'].values())==set(expected.values()),'INSPECT_MAP')
        raw=file.read_bytes()
        rows=[dict(ref=r,value=v,model=model,supplier=code) for r,*_ in parts for v,model,code in [lookup(r,variant)]]
        prices=m.catalog37.prices(True,True)
        models={x['supplier']:x['model'] for x in rows}
        check(all(code not in prices or model==prices[code]['model'] for code,model in models.items()),'MODEL')
        quote=market32.subtotal(dict(rows=rows,file=file.name,sha256=hashlib.sha256(raw).hexdigest()),boards,prices,models)
        quote.update(boards=boards,currency='USD',unitScale=10000,bookSHA256=digest(prices),boardQuote='INCOMPLETE',
            verifiedSavings=None,allowPurchase=False)
        return dict(file=file.name,variant=variant,rows=rows,counts=counts,geometry=geom,diagram=diagram,
                    proof=proof,quote=quote,layout=layout,archive=base64.b64encode(raw).decode(),
                    sha256=hashlib.sha256(raw).hexdigest(),nativeStatus='NOT_RUN',release=False)

def recover(raw,count):
    return restore(raw,count,{'CP60_SIGNAL_R1_'+g:g for g in ('G2','G3')},generate)


def restore(raw,count,variants,make):
    check(type(raw) is str and len(raw)<=500000,'SIZE')
    data=base64.b64decode(raw,validate=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        check(len(z.infolist())==2 and all(i.file_size<=3000000 and i.compress_type in (0,8) for i in z.infolist()),'FILE')
        title=strict(z.read('project2.json'))['title']
        check(title in variants,'FILE')
        p=make(variants[title],count)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(p['archive']))) as ref:
            check(sorted(z.namelist())==sorted(ref.namelist()) and all(z.read(k)==ref.read(k) for k in ref.namelist()),'DRIFT')
    p.update(archive=raw,sha256=hashlib.sha256(data).hexdigest())
    p['quote']['sha256']=p['sha256']
    return p

def respond(body):
    from studio import fail
    try:
        op=body['action']
        keys={'op','action','boards'}
        if op=='open':
            check(set(body)==keys|{'archive'},'FIELDS')
            return result('IMPORTED',project=recover(body['archive'],body['boards']))
        check(op in ('preview','confirm') and set(body)==keys|{'before','text'}|({'ticket'} if op=='confirm' else set()),'FIELDS')
        new=PARAMS.get(body['text'])
        check(new,'UNSUPPORTED_TEXT')
        count=body['boards']
        previous=recover(body['before'],count) if body['before'] is not None else None
        check(not previous or previous['variant']!=new,'NO_CHANGE')
        p=generate(new,count)
        if previous:
            check([a['ref'] for a,v in zip(previous['rows'],p['rows']) if a!=v]==['R3']
                  and previous['geometry']==p['geometry'],'DESIGN')
        info=dict(file=p['file'],variant=new,counts=p['counts'],before=previous['sha256'] if previous else None,
                  text=body['text'],quote=p['quote'],proof=p['proof'],changed=['R3'] if previous else [],
                  comparison='CIRCUIT_CHANGED' if previous else 'NO_BASELINE',release=False)
        # ZIP containers can vary across platforms, compare their member digests.
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(p['archive']))) as z:
            info['members']={k:hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()}
        info['quote']=dict(info['quote'])
        info['quote'].pop('sha256',None)
        ticket=digest(info)
        if op=='preview':return result('PREVIEW',info=info,ticket=ticket)
        check(ticket==body['ticket'],'STALE')
        return result('GENERATED',project=p,receipt=dict(info=info,ticket=ticket,sha256=p['sha256']))
    except Exception as e:
        return fail(str(e) if str(e) in ('COUNT','STALE','NO_CHANGE','UNSUPPORTED_TEXT','FIELDS') else 'ACTIVE60_BLOCKED')
