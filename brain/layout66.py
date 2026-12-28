"""CP66 constrained placement/routing search for the fixed CP63 LED circuit."""
import base64
from copy import deepcopy
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import zipfile

import mcu63 as m
from core_tools import check,items,result
from supply38 import digest

native,c,b=m.native,m.c,m.b
PREFIX='CP66_MCU_'
LAYERS={'2L':(1,2),'4L':(1,15,16,2)}
POWER={1:'GND',15:'GND',16:'V33',2:'GND'}
CMDS={'优化双层布局':'2L','改为四层板':'4L','改回双层板':'2L'}
STACK=json.loads(Path(__file__).with_name('stack66.json').read_bytes())


def relabel(doc,mode):
    title=PREFIX+mode
    for (kind,_),rows in doc.items():
        if kind in ('BOARD','PCB','SCH','SCH_PAGE'):
            items(rows,'META')[0][1]['title']=title
    sheet,sym,dev=b.rc_sheet.frame(doc)
    for key,value in [('Title','MCU / LED / '+mode),('Rev','S66'),('File',title)]:
        sheet[key]['value']=sym[key]['value']=value
        dev[key]=' '+value
    for _,v in items(c.page(doc),'TEXT'):
        if 'COSTPILOT' in v.get('value',''):
            v['value']=v['value'].replace('S63','S66 / '+mode)


def four(pc):
    # Only layer settings and physical records from the repository CP98_BUS4.
    settings={k:v for t,k,v in STACK if t=='LAYER'}
    for k,v in items(pc,'LAYER'):
        if k in settings:v.update(settings[k])
    pos=1+max(i for i,row in enumerate(pc) if row[0]=='LAYER')
    declared=dict(items(pc,'LAYER'))
    pc[pos:pos]=[('LAYER',k,deepcopy(v)) for k,v in settings.items() if k not in declared]
    pos=next(i for i,row in enumerate(pc) if row[0]=='LAYER_PHYS')
    pc[:]=[row for row in pc if row[0]!='LAYER_PHYS']
    pc[pos:pos]=[(t,k,deepcopy(v)) for t,k,v in STACK if t=='LAYER_PHYS']
    for layer in (15,16):
        pid='ie'+str(800+layer)
        v=deepcopy(items(pc,'POUR')[0][1])
        v.update(layerId=layer,netName=POWER[layer],name='POUR'+str(layer-12),
                 zIndex=800+layer,order=layer-12)
        pc.append(('POUR',pid,v))
        key=json.dumps(['RULE_SELECTOR',['POUR',pid]],separators=(',',':'))
        pc.append(('RULE_SELECTOR',key,deepcopy(items(pc,'RULE_SELECTOR')[0][1])))
    for _,line in items(pc,'LINE'):
        if line['layerId']==2:
            line['layerId']={'V33':16,'GND':15}[line['netName']]


def place_route(doc,mode,x2,inset,trunk):
    pc=c.bridge.pcb_of(doc)
    # Move the second I2C pull-up as one unit including all visible attributes.
    pid=next(i for i,v in items(pc,'COMPONENT') if c.children(pc,i).get('Designator')=='R2')
    dict(items(pc,'COMPONENT'))[pid]['x']=b.mil(x2)
    for _,v in items(pc,'ATTR'):
        if v.get('parentId')==pid and v.get('x') is not None:
            v['x']=b.mil(x2)
    for _,v in items(pc,'VIA'):
        if v['netName']=='V33' and abs(v['centerX']*.0254-31)<.001:
            v['centerX']=b.mil(x2)
    for _,line in items(pc,'LINE'):
        for side in ('start','end'):
            x,y=side+'X',side+'Y'
            u=round(line[x]*.0254,4)
            n=line['netName']
            if u==31 and n in ('SDA','V33'):line[x]=b.mil(x2)
            if u==16 and n=='UART_RX':line[x]=b.mil(16+inset)
            if u==26 and n=='UART_TX':line[x]=b.mil(26-inset)
            if n=='V33' and line['layerId']==2 and round(-line[y]*.0254,4)==25:
                line[y]=b.mil(-trunk)
    pc[:]=[(t,k,v) for t,k,v in pc if t!='LINE' or
           (v['startX'],v['startY'])!=(v['endX'],v['endY'])]
    if mode=='4L':four(pc)


def audit(doc,mode):
    pc=c.bridge.pcb_of(doc)
    layers=LAYERS[mode]
    active={json.loads(k)[1] for k,v in items(pc,'LAYER')
            if v['layerType'] in ('TOP','BOTTOM','SIGNAL','PLANE') and v['use']}
    check(active==set(layers),'ACTIVE_COPPER')
    phys=sorted((v['zIndex'],json.loads(k)[1]) for k,v in items(pc,'LAYER_PHYS'))
    expected=[3,7,5,1,362]+([15,363,16,364] if mode=='4L' else [])+[2,6,8,4]
    check(phys==list(enumerate(expected,1)),'STACK')
    if mode=='4L':
        check(all((t,k,v) in pc for t,k,v in STACK),'STACK_PROFILE')
    fills=items(pc,'POUR')
    check({v['layerId']:v['netName'] for _,v in fills}=={n:POWER[n] for n in layers},'POUR_NET')
    for _,v in fills:
        check(v['path']==fills[0][1]['path'] and not v['keepIsland'],'POUR_AREA')
    for _,via in items(pc,'VIA'):
        check(via['viaType']=='NORMAL' and via['layerId']==12 and not via['unusedInnerLayers'],'VIA_SPAN')
    for n in layers[1:-1]:
        check({v['netName'] for _,v in items(pc,'LINE') if v['layerId']==n}=={POWER[n]},'INNER_NET')
    return m.audit_links(doc,'LED',layers=layers)


def measure(doc):
    issues=[]
    layout=native.quality.board_checks(doc,issues)
    check(not issues,'SILK')
    return layout


@lru_cache(maxsize=2)
def optimize(mode):
    src=m.compose('LED')
    baseline=measure(src)
    relabel(src,mode)
    candidates=[]
    rejected=[]
    for x in (31,32):
        for inset in (0,.5,.9):
            for trunk in (25,23.3,18.53):
                doc=deepcopy(src)
                place_route(doc,mode,x,inset,trunk)
                try:
                    proof=audit(doc,mode)
                    metric=measure(doc)
                except ValueError as exc:
                    rejected.append(str(exc).split(' ')[0])
                    continue
                rank=(metric['lengthMm'],abs(x-32),metric['tracks'],-proof['minBoxGapMM'])
                candidates.append((rank,doc,(x,inset,trunk)))
    check(candidates,'NO_SOLUTION '+str(rejected[:3]))
    score,best,(x,inset,trunk)=min(candidates,key=lambda row:row[0])
    check(score[0]<baseline['lengthMm'],'NO_IMPROVEMENT')
    return best,dict(tested=len(candidates)+len(rejected),feasible=len(candidates),
                     baselineMm=baseline['lengthMm'],baselineVias=baseline['vias'],
                     lengthMm=score[0],savedMm=round(baseline['lengthMm']-score[0],3),
                     r2X=x,uartInset=inset,powerY=trunk)


def compose(mode):
    return deepcopy(optimize(mode)[0])


def generate(mode,count):
    check(type(count) is int and 1<=count<=10000,'COUNT')
    return deepcopy(_generated(mode,count))


@lru_cache(maxsize=4)
def _generated(mode,count):
    p=native.build(mode,count,PREFIX,compose,m.contract('LED'),audit,'S66','MCU / LED / '+mode,
                   m.parts('LED'),lambda ref,_:m.bom(ref,'LED'))
    with native.TemporaryDirectory() as tmp:
        path=Path(tmp)/p['file']
        path.write_bytes(base64.b64decode(p['archive']))
        doc=c.docs(path)
        p['geometry']['pads']=list(m.pad_rows(doc))
        page=c.page(doc)
        uid,inst=next((k,v) for k,v in items(page,'COMPONENT') if c.children(page,k).get('Designator')=='U1')
        sym=doc['SYMBOL',c.children(page,uid)['Symbol']]
        for _,v in items(sym,'ATTR'):
            if v['key']=='Pin Number':
                p['diagram']['labels'].append(['pin',inst['x']+v['x'],inst['y']+v['y'],v['value'],6,'middle'])
    p['routes']=dict(optimize(mode)[1],stack=[dict(id=n,net=POWER[n],mm=p['layout']['byLayerMm'].get(str(n),0))
                                             for n in LAYERS[mode]])
    return p


def recover(raw,boards):
    return native.restore(raw,boards,{PREFIX+k:k for k in LAYERS},generate)


def respond(body):
    from studio import fail
    try:
        action=body['action']
        count=body['boards']
        check(type(count) is int and 1<=count<=10000,'COUNT')
        fields={'op','action','boards'}
        if action=='open':
            check(set(body)==fields|{'archive'},'FIELDS')
            return result('IMPORTED',project=recover(body['archive'],count))
        check(action in ('preview','confirm') and set(body)==fields|{'before','text'}|
              ({'ticket'} if action=='confirm' else set()),'FIELDS')
        check(body['text'] in CMDS,'ROUTE_TEXT')
        mode=CMDS[body['text']]
        old=None if body['before'] is None else recover(body['before'],count)
        check(old is None or old['variant']!=mode,'ROUTE_SAME')
        p=generate(mode,count)
        info=dict(file=p['file'],variant=mode,text=body['text'],before=old['sha256'] if old else None,
                  quote={k:v for k,v in p['quote'].items() if k!='sha256'},counts=p['counts'],
                  routes=p['routes'],proof=p['proof'],changed=[],release=False)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(p['archive']))) as z:
            info['members']={k:hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()}
        ticket=digest(info)
        if action=='preview':return result('PREVIEW',info=info,ticket=ticket)
        check(ticket==body['ticket'],'STALE')
        return result('GENERATED',project=p,receipt=dict(info=info,ticket=ticket,sha256=p['sha256']))
    except Exception as exc:
        return fail(str(exc) if str(exc) in ('COUNT','FIELDS','ROUTE_TEXT','ROUTE_SAME','STALE') else 'ROUTE_BLOCKED')
