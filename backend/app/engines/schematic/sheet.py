"""Shared, bounded A4 schematic geometry. Coordinates increase upward in the editor."""
from copy import deepcopy
from .planner import audit, layout, require, rect, BOUNDS


def mirror(page):
    p=deepcopy(page)
    def flip(pt):
        return pt[0],740-pt[1]
    def box(b):
        return [b[0],740-b[3],b[2],740-b[1]]
    for c in p['parts']:
        c['y']=740-c['y']
        c['body']=box(c['body'])
    p['bodies']={k:box(v) for k,v in p['bodies'].items()}
    p['pins']={k:flip(v) for k,v in p['pins'].items()}
    for l in p['lines']:l['path']=list(map(flip,l['path']))
    for a in p['ports']:
        a['point']=flip(a['point'])
        if a['kind']!='BI':a['rotation']=(a['rotation']+180)%360
    p['junctions']={n:list(map(flip,v)) for n,v in p['junctions'].items()}
    p['checks']=audit(p)
    return p

def arrange(p):
    key=p['profile']
    def move(ref,x,y,flip=False):
        part=next(t for t in p['parts'] if t['ref']==ref)
        def shift(pt):
            return (pt[0]-part['x']+x,(pt[1]-part['y'])*(-1 if flip else 1)+y)
        def box(b):
            (a,b),(c,d)=shift(b[:2]),shift(b[2:])
            return [a,min(b,d),c,max(b,d)]
        for i in part['pins']:
            k=ref+'.'+i
            p['pins'][k]=shift(p['pins'][k])
        p['bodies'][ref]=box(p['bodies'][ref])
        part.update(body=box(part['body']),x=x,y=y,rotation=(part['rotation']+180*flip)%360)
    if key!='555':
        move('C1',405,265,True)
        move('C2',675,265,True)
    else:
        move('R1',690,510)
        move('R2',730,435)
        move('C1',885,325)
        move('C2',705,285)
        move('R3',380,285)
        move('LED1',290,235)
    p['lines']=[]
    def line(net,*points):
        p['lines'].append(dict(net=net,path=[p['pins'][v] if isinstance(v,str) else v for v in points]))
    for port in p['ports']:
        pin=port['pin']
        x,y=p['pins'][pin]
        if key!='555':
            if pin=='U1.1':
                path=[(455,380),(455,415),(480,415)] if key=='3V3' else [(540,300)]
            else:path=[(x,210)]
        else:
            path={'U1.1':[(450,390),(450,430),(425,430)],'U1.2':[(415,380)],
                  'U1.4':[(450,360),(450,325),(425,325)],'U1.6':[(655,370)],
                  'U1.8':[(620,390),(620,435)],'R1.1':[(640,510),(640,550)],
                  'R2.2':[(785,435)],'C1.1':[(835,325)],'C1.2':[(940,325),(940,280)],
                  'C2.2':[(760,285),(760,245)],'LED1.2':[(235,235),(235,195)]}[pin]
        # Ground (0) extends down in the PDF, power (0) extends up.
        if port['kind']!='BI':
            port['rotation']=0
        port['point']=path[-1]
        line(port['net'],pin,*path)
    if key=='3V3':
        line('VIN','U1.3',(405,360),'C1.1')
        line('VOUT','U1.2',(425,370),(425,440),(620,440),(620,370))
        line('VOUT','U1.4',(620,370),(675,370),'C2.2')
        p['junctions']={'VIN':[],'VOUT':[(620,370)]}
    elif key=='1V8':
        line('VIN','U1.3',(405,390),'C1.1')
        line('VOUT','U1.4','U1.2',(675,390),'C2.2')
    else:
        line('N_DIS','U1.7',(710,380),'R2.1','R1.2')
        line('N_CTRL','U1.5',(670,360),(670,285),'C2.1')
        line('N_OUT','U1.3',(360,370),'R3.1')
        line('N_LED','R3.2',(400,235),'LED1.1')
    p['hidePortLabels']=True
    p['checks']=audit(p)
    return p


def clear_model_text(page):
    # The earlier native export placed U1's MPN at (510,330).
    # Keep the ground drop and flag clear of the text below U1.
    port,=[p for p in page['ports'] if p['pin']=='U1.1']
    wire,=[l for l in page['lines'] if l['net']=='GND' and l['path'][-1]==port['point']]
    x,y=page['pins']['U1.1']
    port['point']=(465,300)
    wire['path']=[(x,y),(465,y),port['point']]
    page['checks']=audit(page)


# Default A4 drawing only. S32A export: title starts near (460,190).
# Enlarge it, then require 20 extra grid units. Values are not PCB rules.
TITLE_X, TITLE_Y, GAP = 450, 195, 20


def envelopes(p):
    for ref,(l,b,r,t) in p['bodies'].items():
        # Leave room for library designator, value or model text.
        yield ref,(l-40,b-28,r+55,t+30)
    for port in p['ports']:
        x,y=port['point']
        dx,dy=(60,12) if port['kind']=='BI' else (20,35)
        yield port['pin'],(x-dx,y-dy,x+dx,y+dy)
    for line in p['lines']:
        for a,b in zip(line['path'],line['path'][1:]):
            yield line['net'],rect([a,b],2)


def inspect_frame(page):
    bottom=[]
    for name,(x,y,u,v) in envelopes(page):
        require(BOUNDS[0]<=x<=u<=BOUNDS[2] and BOUNDS[1]<=y<=v<=BOUNDS[3],
                'A4 edge '+name)
        if u>=TITLE_X-GAP:
            require(y>=TITLE_Y+GAP,'A4 title block '+name)
            bottom.append(y)
    return min(bottom)-TITLE_Y if bottom else None


def place(page,dy,compact):
    # Stretch only empty horizontal spans. Keep each symbol rigid.
    def xy(pt):
        x,y=pt
        dx=0 if compact else (-45 if x<=455 else 45 if x>=620 else 0)
        return x+dx,y+dy

    def bounds(box):
        a,b=xy(box[:2]),xy(box[2:])
        require(b[0]-a[0]==box[2]-box[0],'spacing would stretch a symbol')
        return (*a,*b)

    for c in page['parts']:
        c['x'],c['y']=xy((c['x'],c['y']))
        c['body']=bounds(c['body'])
    page['bodies']={k:bounds(v) for k,v in page['bodies'].items()}
    page['pins']={k:xy(v) for k,v in page['pins'].items()}
    for line in page['lines']:
        line['path']=list(map(xy,line['path']))
    for port in page['ports']:
        port['point']=xy(port['point'])
    page['junctions']={k:list(map(xy,v)) for k,v in page['junctions'].items()}
    page['checks']=audit(page)
    page['frame']=dict(paper='A4',yUp=True,shiftY=dy,titleClearance=inspect_frame(page),
                       titleX=TITLE_X,titleY=TITLE_Y,minimum=GAP)
    return page


def sheet_layout(key,compact=True,*,alternate=False):
    """Preview the observed orientation. Both 555 variants must share the U1 anchor."""
    page=layout(key)
    if key=='555':
        page=mirror(page)
    arrange(page)
    if key=='1V8':
        clear_model_text(page)
    variants=[page]
    if key=='555':
        variants.append(mirror(page))
    require(not alternate or len(variants)==2,'no alternate')
    # Conservative common vertical offset for either horizontal spacing.
    low=min(b for p in variants for _,(_,b,u,_) in envelopes(p) if u+45>=TITLE_X-GAP)
    dy=max(0,(TITLE_Y+GAP-low+4)//5*5)
    return place(variants[int(alternate)],dy,compact)
