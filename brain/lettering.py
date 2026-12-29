"""Create a separate text-only review copy. No component, pin, wire or copper is moved."""
from copy import deepcopy
from pathlib import Path
import tempfile
import core_tools as c
from quality import items, check, one, evaluate, target_symbols, sheet_box, contains, shift


def propose(d):
    sheet=c.page(d)
    original=evaluate(d)
    edits=[]

    def change(area,uid,field,record,to):
        if record[field]!=to:
            edits.append(dict(area=area,id=uid,field=field,before=record[field],after=to))
            record[field]=to

    # All instances of a shared network flag must use the same outline.
    flags=list(target_symbols(d,sheet))
    for sym in sorted({row[3] for row in flags}):
        group=[row for row in flags if row[3]==sym]
        if all(contains(r,sheet_box(v)) for _,v,r,*_ in group):
            continue
        poly=group[0][4]
        check([(a['x'],a['y']) for a in poly['points']]==
              [(0,0),(-3.75,-5),(-15,-5),(-15,0),(-15,5),(-3.75,5),(0,0)],'FLAG_TEMPLATE')
        width=max(len(v['value'])*v['fontSize']*.62 for _,v,*_ in group)
        length=max(15,round(width+7.75,4))
        for idx in [2,3,4]:
            change('flag',sym,'x',poly['points'][idx],-length)
            edits[-1]['point']=idx
        for i,v,_,_,_,part in group:
            x,y=shift(part,-(length+3.75)/2,0,'rotation')
            check(abs(y-v['y'])<1e-4,'FLAG_ORIGIN')
            change('attr',i,'x',v,round(x,5))

    # Only move the two proven title/annotation collisions in the reference layouts.
    for row in original['issues']:
        if row['kind']=='SHEET_EDGE' and row['target'].startswith('C17/Nominal 10n #'):
            i=row['target'].split('#')[-1]
            v=dict(items(sheet,'ATTR'))[i]
            check((v['x'],v['y'])==(1290,995),'NOMINAL_TEMPLATE')
            change('attr',i,'y',v,992)
        if row['kind']=='TEXT_OVERLAP' and row['target'].startswith('J1/Designator J1 #'):
            i=row['other'].split(' ')[0]
            v=dict(items(sheet,'TEXT'))[i]
            check(v['value'].startswith('01     I2C') and v['x']==80,'HEADING_TEMPLATE')
            change('text',i,'x',v,180)
    return edits


def verify(before,after,changes,title):
    # Reverse only recorded changes and project titles; compare all other parsed records.
    doc=deepcopy(after)
    sheet=c.page(doc)
    for e in reversed(changes):
        where,uid,f=e['area'],e['id'],e['field']
        if where=='flag':
            check(f=='x' and e['point'] in (2,3,4),'FLAG_EDIT')
            row=one(v for _,v in items(doc['SYMBOL',uid],'POLY') if v['closed'])['points'][e['point']]
        elif where=='attr':
            row=dict(items(sheet,'ATTR'))[uid]
            check((row['key'],f) in [('Name','x'),('Nominal','y')],'FIELD_EDIT')
        else:
            check(where=='text' and f=='x','HEADING_EDIT')
            row=dict(items(sheet,'TEXT'))[uid]
        check(row[f]==e['after'],'UNEXPECTED_EDIT')
        row[f]=e['before']
    for k in before:
        if k[0] in ('BOARD','SCH','SCH_PAGE','PCB'):
            meta=one(v for _,v in items(doc[k],'META'))
            check(meta['title']==title,'TITLE')
            meta['title']=one(v for _,v in items(before[k],'META'))['title']
    c.restore_frame(before,doc,title)
    check(doc==before,'UNRELATED_DRIFT')


def make(source,folder,title):
    src=c.docs(source)
    d=deepcopy(src)
    changes=propose(d)
    check(changes,'NO_TEXT_PATCH')
    for (kind,_),rows in d.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            one(v for _,v in items(rows,'META'))['title']=title
    c.sync_new_frame(d,title)
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/(title+'.epro2')
        c.bridge.encode(source,d,target)
        after=c.docs(target)
        verify(src,after,changes,title)
        c.audit(target,c.pin_map(c.bridge.pcb_of(src)))
        check(evaluate(after)['score']>evaluate(src)['score'] and not evaluate(after)['issues'],'UNRESOLVED')
        data=target.read_bytes()
    dest=Path(folder)/target.name
    with dest.open('xb') as f:
        f.write(data)
    return dest,changes
