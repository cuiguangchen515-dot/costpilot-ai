"""Geometry readback for the supported ADC/NODE templates, not a native renderer."""
import core_tools as c
from engineering import check


def view(doc,*,inspect=False):
    sheet=c.page(doc)
    paths=[]
    terminals=[]
    wire_nets={}
    nets=c.pin_map(c.bridge.pcb_of(doc)) if inspect else {}
    labels=[]
    def path(points,kind):
        paths.append([kind,' '.join(f'{x:g},{y:g}' for x,y in points)])
    def label(x,y,text,size,align,kind):
        labels.append([kind,round(x,4),round(y,4),text,size,align])
    for uid,part in c.items(sheet,'COMPONENT'):
        a=c.children(sheet,uid)
        if not a.get('Designator'):
            continue
        x,y=part['x'],part['y']
        check(not part['rotation'] and not part['isMirror'],'ORIENTATION')
        sym=doc['SYMBOL',a['Symbol']]
        for _,r in c.items(sym,'RECT'):
            x1,y1,x2,y2=x+r['dotX1'],y+r['dotY1'],x+r['dotX2'],y+r['dotY2']
            path([(x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1)],'symbol')
        for _,p in c.items(sym,'POLY'):
            path([(x+v['x'],y+v['y']) for v in p['points']],'symbol')
        for pid,p in c.items(sym,'PIN'):
            if inspect:
                key=a['Designator']+'.'+c.children(sym,pid)['Pin Number']
                terminals.append([key,nets[key],x+p['x'],y+p['y'],c.children(sym,pid)['Pin Name']])
            if p['rotation'] in (90,270):
                px,py=x+p['x'],y+p['y']
                path([(px,py),(px,py+(1 if p['rotation']==270 else -1)*p['length'])],'symbol')
                continue
            check(p['rotation'] in (0,180),'PIN_ROTATION')
            sign=1 if not p['rotation'] else -1
            px,py=x+p['x'],y+p['y']
            path([(px,py),(px+sign*p['length'],py)],'symbol')
            if len(c.items(sym,'PIN'))>2:
                label(px+sign*(p['length']+3),py,c.children(sym,pid)['Pin Name'],5.8,
                      'start' if sign==1 else 'end','pin')
    for _,seg in c.items(sheet,'LINE'):
        if inspect:
            wire_nets[str(len(paths))]=c.children(sheet,seg['lineGroup'])['NET']
        path([(seg['startX'],seg['startY']),(seg['endX'],seg['endY'])],'wire')
    for _,v in c.items(sheet,'ATTR'):
        if v['key'] not in ('NET','Designator','Nominal','Value') or not v['valueVisible'] or not v.get('value'):
            continue
        align={'LEFT_BOTTOM':'start','RIGHT_BOTTOM':'end','CENTER_MIDDLE':'middle'}[v['align']]
        label(v['x'],v['y']-(v['fontSize']/2 if align!='middle' else 0),
              v['value'],v['fontSize'],align,v['key'])
    for _,v in c.items(sheet,'TEXT'):
        label(v['x'],v['y']-v['fontSize']/2,v['value'],v['fontSize'],'start','text')
    if inspect:
        return dict(paths=paths,labels=labels,terminals=terminals,wireNets=wire_nets)
    return dict(paths=paths,labels=labels)
