"""Review-only native copies. Keep original labels, user edits and net bindings."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import core_tools as c
import quality as q
import bus_layout as bus
import lettering

def clear_labels(doc):
    pcb=c.bridge.pcb_of(doc)
    targets=bus.projections(pcb)
    lines=[(*bus.segment(v),bus.mm(v['width'])/2) for _,v in c.items(pcb,'LINE') if v['layerId']==1]
    moves=[]
    # Search within 1.5 mm in 0.125 mm steps. Prefer small single-axis moves.
    offsets=sorted((i*i+j*j,abs(i*j),i,j) for i in range(-12,13) for j in range(-12,13)
                   if 0<i*i+j*j<=144)
    for ref in targets:
        uid,v=q.one((u,v) for u,v in c.items(pcb,'ATTR') if v['key']=='Designator' and v['value']==ref)
        x,y=v['x'],v['y']
        comp=c.attrs(pcb)[ref][0]
        points=[(x+i*.125/q.MM,y+j*.125/q.MM) for _,__,i,j in offsets]
        # If the original side is congested, try a centered label on another side.
        for step in range(12,23):
            points.extend((comp['x']+i*step*.125/q.MM,comp['y']+j*step*.125/q.MM)
                          for i,j in [(0,1),(0,-1),(1,0),(-1,0)])
        angle=v['angle']
        alternatives=[(a,b,angle) for a,b in points]
        if angle==0:
            # Search upright 90-degree side labels only after trying horizontal text.
            alternatives.extend((comp['x']+i*.125/q.MM,comp['y']+j*.125/q.MM,90)
                        for _,__,i,j in sorted((i*i+j*j,abs(i*j),i,j) for i in range(-20,21)
                        for j in range(-20,21) if 12**2<=i*i+j*j<=20**2 and min(abs(i),abs(j))<=3))
        for a0,b0,rotation in alternatives:
            v.update(x=round(a0,6),y=round(b0,6),angle=rotation)
            r=bus.rect(q.silk_box(v))
            if any(bus.to_box(a,b,r)<w+.10 for a,b,w in lines):
                continue
            issues=[]
            q.board_checks(doc,issues)
            if not issues:
                moves.append(dict(ref=ref,id=uid,old=[x,y,angle],new=[v['x'],v['y'],rotation],dxMm=bus.mm(a0-x),dyMm=bus.mm(y-b0)))
                break
        else:
            v.update(x=x,y=y,angle=angle)
    return moves

def closeups(before,after,moves):
    pcb=c.bridge.pcb_of(before)
    lines=[(*bus.segment(v),bus.mm(v['width'])) for _,v in c.items(pcb,'LINE') if v['layerId']==1]
    def label(doc,uid):
        v=dict(c.items(c.bridge.pcb_of(doc),'ATTR'))[uid]
        return dict(x=bus.mm(v['x']),y=-bus.mm(v['y']),angle=-v['angle'],size=bus.mm(v['fontSize']))
    for m in moves:
        m['labels']=[label(d,m['id']) for d in (before,after)]
        comp=c.attrs(pcb)[m['ref']][0]
        x,y=bus.mm(comp['x']),-bus.mm(comp['y'])
        m['center']=[x,y]
        m['traces']=[[a[0],32-a[1],b[0],32-b[1],w] for a,b,w in lines
                     if bus.dist((x,32-y),a,b)<6]

def make(src,folder,title,family,layers=None):
    initial=c.docs(src)
    base=q.evaluate(initial)
    orig=c.bridge.pcb_of(initial)
    with TemporaryDirectory() as tmp:
        edits=[]
        extra={}
        if family=='BUS' and base['decision']!='GEOMETRY_OK':
            candidate,edits,extra['layout']=bus.make(src,tmp,title,layers)
        elif base['issues']:
            candidate,edits=lettering.make(src,tmp,title)
        else:
            candidate=src
        before=c.docs(candidate)
        doc=deepcopy(before)
        moves=clear_labels(doc)
        if moves:
            # No silent renames of an unrecognized input.
            q.check(candidate!=src,'UNSUPPORTED_SOURCE')
            output=Path(folder)/candidate.name
            q.check(not output.exists(),'EXISTS')
            staged=Path(tmp)/'silk'/candidate.name
            staged.parent.mkdir()
            c.bridge.encode(candidate,doc,staged)
            restored=c.docs(staged)
            q.check(restored==doc,'SILK_READBACK')
            attrs=dict(c.items(c.bridge.pcb_of(restored),'ATTR'))
            for m in moves:
                v=attrs[m['id']]
                q.check(v['key']=='Designator' and v['value']==m['ref'] and [v['x'],v['y'],v['angle']]==m['new'],'LABEL')
                v['x'],v['y'],v['angle']=m['old']
            q.check(restored==before,'COPPER_OR_OTHER_DRIFT')
            closeups(before,doc,moves)
            candidate=staged
        else:
            output=Path(folder)/candidate.name
        final=q.evaluate(doc)
        q.check(not final['issues'] and final['decision']=='GEOMETRY_OK' and final['score']>=base['score'],'GRADE')
        c.audit(candidate,c.pin_map(orig))
        extra['optimization']=dict(moves=moves,overlapsBefore=bus.projections(orig),
            overlapsAfter=bus.projections(c.bridge.pcb_of(doc)),originalScore=base['score'],
            requiresRepour=True,release=False,nativeDRC='NOT_RUN')
        if candidate!=src:
            with output.open('xb') as stream:
                stream.write(candidate.read_bytes())
        elif family in ('ADC','NODE'):
            # A clean organized master still needs a separate, named review copy.
            for (kind,_),records in doc.items():
                if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
                    q.one(v for _,v in c.items(records,'META'))['title']=title
            q.check(c.sync_new_frame(doc,title),'COPY_FRAME')
            output=Path(folder)/(title+'.epro2')
            q.check(not output.exists(),'EXISTS')
            c.bridge.encode(src,doc,output)
            q.check(c.docs(output)==doc and q.evaluate(doc)['decision']=='GEOMETRY_OK','COPY_READBACK')
            c.audit(output,c.pin_map(orig))
        else:
            output=src
        return output,edits,extra

def compose(src,folder,title,family,layers):
    q.check(family in ('ADC','BUS') and layers in (4,6),'COMBINATION')
    old,new=[q.one(p for p in c.CATALOG[k] if p['layers']==layers) for k in (family,'NODE')]
    q.check(c.validate(old)['status']==c.validate(new)['status']=='VALID','VALIDATION')
    with TemporaryDirectory() as tmp:
        baseline=Path(tmp)/src.name
        c._materialize(old,baseline,organized=True)
        q.check(c.docs(src)==c.docs(baseline),'SOURCE_DRIFT')
        target=Path(tmp)/('CPAI1_NODE'+str(layers)+'_base.epro2')
        c._materialize(new,target)
        out,edits,extra=make(target,folder,title,'NODE',layers)
        q.check(out.parent==Path(folder),'NO_OUTPUT')
        extra['combination']=dict(source=old,target=new,modules=c.LABEL['NODE'],
                                  mode='NEW_TEMPLATE',quote='INCOMPLETE',equivalence='UNVERIFIED')
        return out,edits,extra
