"""CH32V003J4M6 reference board. Restricted design edits, no firmware or live pricing."""
from pathlib import Path
import base64,hashlib,io,json,re,zipfile
import active60 as native
from core_tools import check,items,result
from supply38 import digest

c,b=native.c,native.b
TEMPLATE=Path(__file__).with_name('templates')/'CP73_MCU_NATIVE.epro2'
PREFIX='CP63_MCU_'
VERSIONS=('ADC','LED')
WIDTH,HEIGHT=42,29
# CH32V003 DS v1.4 page 11. Aliases share a lead on the SOP8 package.
LEADS={1:('PD6','PA1'),2:('VSS',),3:('PA2',),4:('VDD',),5:('PC1',),
       6:('PC2',),7:('PD1','PC4'),8:('PD5','PD4')}
PHYSICAL={name:n for n,names in LEADS.items() for name in names}
ROLES={'UART_RX':'PD6','UART_TX':'PD5','SWIO':'PD1','SCL':'PC2','SDA':'PC1',
       'GND':'VSS','V33':'VDD','ADC_IN':'PA2','LED_IO':'PA2'}
BASE=('UART_RX','GND','V33','SDA','SCL','SWIO','UART_TX')
LABELS=['PD6/RX','VSS','PA2','VDD','PC1/SDA','PC2/SCL','PD1/SWIO','PD5/TX']
ACTIVE={'U1':[(-60 if n<=4 else 60,(-60+40*(n-1)) if n<=4 else 60-40*(n-5),name)
              for n,name in enumerate(LABELS,1)]}

def allocate(requests):
    occupied={}
    for role,pin in requests:
        check(pin in PHYSICAL,'UNKNOWN_PIN')
        lead=PHYSICAL[pin]
        check(lead not in occupied,'PIN_CONFLICT_'+str(lead))
        check(ROLES.get(role)==pin,'INVALID_FUNCTION')
        occupied[lead]=role
    check(set(occupied)==set(LEADS) and set(BASE)<=set(occupied.values()),'MISSING_FUNCTION')
    return occupied

def pinmap(variant):
    check(variant in VERSIONS,'VARIANT')
    roles=BASE+('ADC_IN' if variant=='ADC' else 'LED_IO',)
    return allocate([(role,ROLES[role]) for role in roles])

def parts(variant):
    io=pinmap(variant)
    rows=[
        ('U1','U1',480,360,21,15,' '.join(io[i] for i in range(1,9))),
        ('J1','J1',130,160,4.5,19.8,'V33 GND'),
        ('C1','C21',420,180,20.7,18.53,'V33 GND'),
        ('C2','C21',290,180,10,19.305,'V33 GND'),
        ('J2','J2',970,160,20.5,5.3,'UART_RX UART_TX'),
        ('J3','J2',970,350,37,7.5,'SWIO GND'),
        ('J4','J2',970,490,37,16.905,'SCL SDA'),
        ('R1','R13',720,450,32,12.825,'V33 SCL'),
        ('R2','R13',830,530,31,20.825,'SDA V33')]
    if variant=='ADC':
        return rows+[('J5','J1',130,390,4.5,12.5,'ADC_IN GND')]
    return rows+[('R3','R11',280,380,11.5,15.635,'LED_A LED_IO'),
                 ('D1','D31',170,410,6,14.8475,'GND LED_A')]

def contract(variant):
    return {ref+'.'+str(i):net for ref,*_,names in parts(variant) for i,net in enumerate(names.split(),1)}

def bom(ref,variant):
    if ref=='U1':return 'CH32V003J4M6','CH32V003J4M6','C5346354'
    if ref in ('R1','R2'):return '4k7','0603WAF4701T5E','C23162'
    if ref=='R3':return native.bom('R1','G2')
    if ref=='C1':return native.bom('C4','G2')
    return native.bom(ref,'G2')

def package(sym,fp,ref):
    # Only the record structure is reused. Replace all SO14 pads, names and body outlines.
    keep={k for k,_ in items(sym,'PIN') if int(c.children(sym,k)['Pin Number'])<=8}
    drop={k for k,_ in items(sym,'PIN') if k not in keep}
    sym[:]=[(t,i,v) for t,i,v in sym if i not in drop and v.get('parentId') not in drop]
    for k,v in items(sym,'PIN'):
        n=int(c.children(sym,k)['Pin Number'])
        x,y,label=ACTIVE[ref][n-1]
        v.update(x=x,y=y,rotation=0 if x<0 else 180)
        for _,attr in items(sym,'ATTR'):
            if attr['parentId']!=k:continue
            if attr['key']=='Pin Name':
                attr.update(x=-41 if x<0 else 41,y=y,value=label,fontSize=7,valueVisible=True,
                            align='LEFT_MIDDLE' if x<0 else 'RIGHT_MIDDLE')
            if attr['key']=='Pin Number':
                attr.update(x=-53 if x<0 else 53,y=y-6,fontSize=6,align='CENTER_MIDDLE',valueVisible=True)
    fp[:]=[(t,i,v) for t,i,v in fp if t!='PAD' or int(v['num'])<=8]
    title='CP63_SOP8_127'
    items(fp,'META')[0][1]['title']=title
    for _,v in items(fp,'ATTR'):
        if v['key']=='Name':v['value']='CostPilot:'+title
    for _,v in items(fp,'POLY'):
        x,y=map(b.mil,(3.8,2.85) if v['layerId']==76 else (1.95,2.45))
        v['path']=[-x,y,'L',-x,-y,x,-y,x,y,-x,y]
    # Small silk triangle on the pin-1 side, clear of the pads.
    x,y=b.mil(-3.1),b.mil(2.8)
    fp.append(('POLY','ie63',dict(items(fp,'POLY')[0][1],layerId=3,zIndex=63,width=b.mil(.16),
        path=[x,y,'L',x+b.mil(.55),y,x,y+b.mil(.55),x,y])))
    for _,v in items(fp,'PAD'):
        n=int(v['num'])
        v.update(centerX=b.mil(-2.7 if n<=4 else 2.7),centerY=b.mil(1.905-1.27*((n-1) if n<=4 else (8-n))))
        v['defaultPad'].update(width=b.mil(1.65),height=b.mil(.60))
    return b.digest(title),'CostPilot:'+title

def schematic(page,old,add,variant):
    def note(x,y,label,size=12):
        add(page,'TEXT',dict(items(old,'TEXT')[0][1],x=x,y=y,value=label,fontSize=size))
    note(75,75,'COSTPILOT   /   MCU    '+variant+'    /    S63',16)
    note(640,75,'CH32V003J4M6     /     3V3     /     SOP8')
    note(76,105,'01   POWER')
    note(680,105,'02   UART   /   MCU RX, TX')
    note(366,257,'03   MCU   /   INTERNAL CLOCK')
    note(815,274,'04   DEBUG')
    note(815,403,'05   I2C')
    note(76,303,'06   '+('ANALOG  /  A0' if variant=='ADC' else 'STATUS  /  ACTIVE HIGH'))
    note(80,550,'PORT MAP    /    3V3 LOGIC ONLY',14)
    note(80,590,'J1    V33     GND                J2    RX     TX                J3    SWIO     GND')
    note(80,625,'J4    SCL     SDA                '+('J5    ADC_IN     GND' if variant=='ADC' else 'D1    PA2 VIA R3'))
    note(80,664,'PC4, PA1 AND PD4 SHARE PINS. KEEP UNUSED ALIASES HIGH-Z.',10)
    note(80,692,'UART AND I2C USE COMMON GROUND AT J1. EXTERNAL 3V3 SUPPLY.',10)
    tag=next(v for _,v in items(old,'ATTR') if v['key']=='NET')
    def wire(net,x,y,*pts):
        group=add(page,'WIRE',dict(items(old,'WIRE')[0][1]))
        for (u,v),(w,h) in zip(pts,pts[1:]):
            add(page,'LINE',dict(items(old,'LINE')[0][1],lineGroup=group,startX=u,startY=v,endX=w,endY=h))
        add(page,'ATTR',dict(tag,parentId=group,value=net,x=x,y=y,fontSize=10))
    wire('V33',230,138,(190,150),(290,150),(420,150))
    wire('GND',236,227,(190,170),(220,170),(220,210),(290,210),(420,210))
    wire('UART_RX',760,140,(720,150),(910,150))
    wire('UART_TX',760,192,(720,170),(910,170))
    wire('UART_RX',358,288,(310,300),(420,300))
    wire('GND',362,328,(340,340),(420,340))
    wire('V33',360,446,(340,420),(420,420))
    wire('UART_TX',603,288,(540,300),(660,300))
    wire('SWIO',685,328,(540,340),(910,340))
    wire('GND',852,383,(810,360),(910,360))
    wire('SCL',664,468,(540,380),(650,380),(650,480),(720,480),(910,480))
    wire('SDA',660,522,(540,420),(600,420),(600,500),(830,500),(910,500))
    wire('V33',746,410,(720,390),(720,420))
    wire('V33',858,582,(830,560),(830,590))
    if variant=='ADC':
        wire('ADC_IN',270,368,(190,380),(420,380))
        wire('GND',243,433,(190,400),(240,400),(240,410))
    else:
        wire('LED_IO',366,368,(310,380),(420,380))
        wire('LED_A',194,369,(170,380),(250,380))
        wire('GND',204,467,(170,440),(170,470))

def route(pc,board,add,variant):
    def line(net,*pts,layer=1):
        for (x,y),(u,v) in zip(pts,pts[1:]):
            add(pc,'LINE',dict(items(board,'LINE')[0][1],netName=net,layerId=layer,
                startX=b.mil(x),startY=b.mil(-y),endX=b.mil(u),endY=b.mil(-v),
                width=b.mil(.32 if net in ('V33','GND') else .24)))
    def via(net,x,y):
        add(pc,'VIA',dict(items(board,'VIA')[0][1],netName=net,centerX=b.mil(x),centerY=b.mil(-y),
                          holeDiameter=b.mil(.52),viaDiameter=b.mil(.86)))
    line('UART_RX',(19.05,4.03),(16,4.03),(16,13.095),(18.3,13.095))
    line('UART_TX',(21.95,6.57),(26,6.57),(26,13.095),(23.7,13.095))
    line('SWIO',(23.7,14.365),(28,14.365),(28,6.23),(35.55,6.23))
    line('SCL',(23.7,15.635),(32,15.635),(35.55,15.635))
    line('SCL',(32,13.65),(32,15.635))
    line('SDA',(23.7,16.905),(28,16.905),(28,18.175),(31,18.175),(38.45,18.175))
    line('SDA',(31,18.175),(31,20))
    line('V33',(3.05,18.53),(10,18.53),(12,18.53),(18.3,18.53),(18.3,16.905))
    line('V33',(18.3,18.53),(19.925,18.53))
    line('V33',(32,12),(33.5,12))
    line('V33',(31,21.65),(31,23.3))
    for x,y in ((12,18.53),(31,23.3),(33.5,12)):via('V33',x,y)
    line('V33',(12,18.53),(12,25),(31,25),(33.5,25),(33.5,12),layer=2)
    line('V33',(31,23.3),(31,25),layer=2)
    line('GND',(18.3,14.365),(14,14.365))
    line('GND',(21.475,18.53),(21.475,20.4))
    line('GND',(38.45,8.77),(38.45,10.5))
    line('GND',(5.95,21.07),(8.25,21.07),(10,21.07),(10,20.08))
    for x,y in ((14,14.365),(21.475,20.4),(38.45,10.5),(8.25,21.07)):via('GND',x,y)
    line('GND',(14,14.365),(14,10.5),layer=2)
    line('GND',(21.475,20.4),(21.475,10.5),layer=2)
    line('GND',(8.25,10.5),(14,10.5),(21.475,10.5),(38.45,10.5),layer=2)
    if variant=='ADC':
        line('ADC_IN',(3.05,11.23),(11.5,11.23),(11.5,15.635),(18.3,15.635))
        line('GND',(5.95,13.77),(8.25,13.77))
        via('GND',8.25,13.77)
        line('GND',(8.25,10.5),(8.25,13.77),(8.25,21.07),layer=2)
    else:
        line('LED_IO',(12.325,15.635),(18.3,15.635))
        line('LED_A',(6,15.635),(10.675,15.635))
        line('GND',(6,14.06),(6,12.4))
        via('GND',6,12.4)
        line('GND',(6,12.4),(6,10.5),(8.25,10.5),(8.25,21.07),layer=2)

def compose(variant):
    return native.assemble(variant,PREFIX+variant,'MCU / 3V3 / '+variant,'S63',parts(variant),
        contract(variant),ACTIVE,TEMPLATE,package,bom,{'U1':0,'C1':0,'D1':270,'R3':0},
        WIDTH,HEIGHT,schematic,lambda *args:route(*args,variant),symbol_offset=90,
        silk_offsets={'U1':3.5,'C1':-2.8,'D1':5.6,'C2':-3.4,'J2':3.6,'R2':-5.5,'R1':3.6})

def pad_rows(doc):
    pcb=c.bridge.pcb_of(doc)
    pins=c.pin_map(pcb)
    for ref,(part,attrs) in c.attrs(pcb).items():
        for _,pad in items(doc['FOOTPRINT',attrs['Footprint']],'PAD'):
            x,y=native.quality.shift(part,pad['centerX'],pad['centerY'])
            w,h=[pad['defaultPad'][k]*.0254 for k in ('width','height')]
            if part['angle']%180:w,h=h,w
            name=ref+'.'+pad['num']
            yield [name,pins[name],round(x*.0254,4),round(-y*.0254,4),round(w,4),round(h,4)]

def audit_links(doc,variant,*,layers=(1,2)):
    pc=c.bridge.pcb_of(doc)
    table=c.attrs(pc)
    check(set(table)=={row[0] for row in parts(variant)},'PARTS')
    pins=c.pin_map(pc)
    for n,role in pinmap(variant).items():
        check(pins.get('U1.'+str(n))==role,'PIN_ROLE')
    check(not any('ATtiny' in str(row) or 'ATTINY' in str(row) for row in doc.values()),'STALE_TEMPLATE')
    check({k: pins.get(k) for k in ('R1.1','R1.2','R2.1','R2.2')}==
          {'R1.1':'V33','R1.2':'SCL','R2.1':'SDA','R2.2':'V33'},'I2C_PULLUPS')
    pads=list(pad_rows(doc))
    for name,net,x,y,w,h in pads:
        if name.startswith('U1.'):
            n=int(name.split('.')[1])
            pt=(18.3 if n<=4 else 23.7,round(13.095+1.27*(n-1 if n<=4 else 8-n),4))
            check((x,y)==pt and (w,h)==(1.65,.6),'SOP8')
        # Include same-net via annuli. A graph reachability test alone misses these.
        for _,via in items(pc,'VIA'):
            dx=abs(x-via['centerX']*.0254)-w/2
            dy=abs(y+via['centerY']*.0254)-h/2
            check(max(dx,dy)-via['viaDiameter']*.0127>=.18,'VIA_PAD '+name)
    return native.audit_board(doc,variant,contract(variant),ACTIVE,bom,WIDTH,HEIGHT,8,layers=layers)

def generate(variant,boards):
    p=native.build(variant,boards,PREFIX,compose,contract(variant),audit_links,'S63',
                   'MCU / '+variant,parts(variant),bom)
    with native.TemporaryDirectory() as tmp:
        path=Path(tmp)/p['file']
        path.write_bytes(base64.b64decode(p['archive']))
        doc=c.docs(path)
        p['geometry']['pads']=list(pad_rows(doc))
        page=c.page(doc)
        uid,inst=next((k,v) for k,v in items(page,'COMPONENT') if c.children(page,k).get('Designator')=='U1')
        sym=doc['SYMBOL',c.children(page,uid)['Symbol']]
        for _,v in items(sym,'ATTR'):
            if v['key']=='Pin Number':
                p['diagram']['labels'].append(['pin',inst['x']+v['x'],inst['y']+v['y'],v['value'],6,'middle'])
    p['pins']=[dict(lead=n,port=LEADS[n][0],alias='/'.join(LEADS[n][1:]),net=net,
                    peers=sorted(k for k,v in contract(variant).items() if v==net and not k.startswith('U1.')))
               for n,net in sorted(pinmap(variant).items())]
    return p

def recover(raw,boards):
    return native.restore(raw,boards,{PREFIX+v:v for v in VERSIONS},generate)

def parse(text):
    check(isinstance(text,str) and 0<len(text)<=60,'MCU_TEXT')
    value=re.sub(r'\s+','',text.upper())
    if value in ('生成ADC采样板','PA2改为ADC输入','使用ADC输入'):return 'ADC'
    if value in ('生成状态灯板','PA2改为状态灯','使用LED状态灯'):return 'LED'
    # Resolve conflicts by package lead even when two different port names are requested.
    extra={'PA2同时接ADC和LED':'PA2','PC4接LED':'PC4','PA1接LED':'PA1',
           'PD4接LED':'PD4','SWIO改为LED':'PD1','PC1接LED':'PC1','PC2接LED':'PC2'}
    if value in extra:
        allocate([(v,ROLES[v]) for v in (*BASE,'ADC_IN')]+[('LED_IO',extra[value])])
    raise ValueError('MCU_TEXT')

def delta(old,new):
    if old is None:return dict(changed=[],added=[],removed=[],pinChanges=[])
    before={row['ref']:row for row in old['rows']}
    after={row['ref']:row for row in new['rows']}
    check(all(before[k]==after[k] for k in before.keys()&after.keys()),'BOM_DRIFT')
    added=sorted(after.keys()-before.keys())
    removed=sorted(before.keys()-after.keys())
    changed=[dict(lead=x['lead'],previous=x['net'],target=y['net'])
             for x,y in zip(old['pins'],new['pins']) if x['net']!=y['net']]
    check(len(changed)==1 and changed[0]['lead']==3 and set(added+removed)=={'J5','R3','D1'},'DELTA')
    return dict(changed=sorted(added+removed),added=added,removed=removed,pinChanges=changed)

def respond(body):
    from studio import fail
    try:
        keys={'op','action','boards'}
        action=body['action']
        count=body['boards']
        check(type(count) is int and 1<=count<=10000,'COUNT')
        if action=='open':
            check(set(body)==keys|{'archive'},'FIELDS')
            return result('IMPORTED',project=recover(body['archive'],count))
        check(action in ('preview','confirm') and set(body)==keys|{'before','text'}|
              ({'ticket'} if action=='confirm' else set()),'FIELDS')
        variant=parse(body['text'])
        old=None if body['before'] is None else recover(body['before'],count)
        check(not old or old['variant']!=variant,'MCU_SAME')
        p=generate(variant,count)
        info=dict(file=p['file'],variant=variant,text=body['text'],before=old['sha256'] if old else None,
                  quote={k:v for k,v in p['quote'].items() if k!='sha256'},counts=p['counts'],proof=p['proof'],
                  pins=p['pins'],comparison='CIRCUIT_CHANGED' if old else 'NO_BASELINE',
                  release=False,**delta(old,p))
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(p['archive']))) as z:
            info['members']={k:hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()}
        ticket=digest(info)
        if action=='preview':return result('PREVIEW',info=info,ticket=ticket)
        check(ticket==body['ticket'],'STALE')
        return result('GENERATED',project=p,receipt=dict(info=info,ticket=ticket,sha256=p['sha256']))
    except Exception as e:
        msg=str(e)
        return fail(msg if msg in ('FIELDS','COUNT','STALE','MCU_TEXT','MCU_SAME') or
                    re.fullmatch('PIN_CONFLICT_[1-8]',msg) else 'MCU_BLOCKED')
