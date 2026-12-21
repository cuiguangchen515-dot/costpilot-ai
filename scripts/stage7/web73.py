"""Read-only S7.3 comparison. A file result never substitutes for editor DRC."""
from pathlib import Path
import json,sys,zipfile,math,csv,io
from web72 import audit,docs,items,props,unique,check,pins,sha

def pcb_of(data):
    pcb,=[v for (kind,_),v in data.items() if kind=='PCB']
    return pcb

def attrs(pcb):
    return unique((props(pcb,i)['Designator'],(c,unique((p['key'],p['value']) for _,p in items(pcb,'ATTR') if p.get('parentId')==i)))
                  for i,c in items(pcb,'COMPONENT'))

def parts(enet):
    return unique((v['props']['Designator'],v['props']) for v in json.loads(enet.read_bytes())['components'].values())

def delta(pcb,en):
    found=attrs(pcb);check(set(found)==set(en),'REFS')
    rows=[]
    for r in sorted(found):
        c,a=found[r];e=en[r]
        check(e.get('Channel ID') and e.get('Name') and c['attrs']['Unique ID']==e['Unique ID'],'SOURCE_ID '+r)
        check('Datasheet' not in e,'UNEXPECTED_SCH_DATASHEET')
        if 'Datasheet' in a:rows.append(['删除属性',r+':数据手册',a['Datasheet'],'-'])
        for label,old,new in [('通道ID',c['attrs'].get('Channel ID',''),e['Channel ID']),('名称',a['Name'],e['Name'])]:
            if old!=new:rows.append(['修改属性',r+':'+label,old,new])
    return rows

def preview(f):
    table=list(csv.reader(io.StringIO(f.read_bytes().decode('utf-16')),delimiter='\t'))
    check(table[0][:5]==['变更','动作','对象','导入前','导入后'],'PREVIEW_HEADER')
    selected=[];other=[]
    for row in table[1:]:
        if not row:continue
        check(len(row)>=5,'INCOMPLETE_ROW')
        if row[0]=='✓':selected.append(row[1:5])
        elif row[1]:other.append(row[:5])
    return dict(selected=selected,other=other,sha256=sha(f))

def check73(n,folder,project,netlist,*,pin_map=None):
    report=audit(n,folder,project,netlist,pin_map=pin_map)
    d=json.loads((folder/'routes.json').read_bytes())
    pcb=pcb_of(docs(project));en=parts(netlist);diff=delta(pcb,en)
    issues=report['issues']
    if diff:issues.append('ATTRIBUTE_DIFF')
    channels=[e['Channel ID'] for e in en.values()]
    if len(channels)!=len(set(channels)):issues.append('CHANNEL_COLLISION')
    if report['observations']:issues.append('FIELD_DIFF')
    height=d['board']['height']
    def mm(c):return c['x']*.0254,height+c['y']*.0254
    for r,(c,a) in attrs(pcb).items():
        p=d['placement'][r]
        if c['layerId']!=1 or c['angle']%360!=p['angle']%360 or math.dist(mm(c),(p['x'],p['y']))>.001:issues.append(r+'_POSE')
    labels=unique((a['value'],a) for _,a in items(pcb,'ATTR') if a['key']=='Designator')
    for r,xy in d['labels'].items():
        a=labels[r]
        if not a['valueVisible'] or a['layerId']!=3 or math.dist(mm(a),xy)>.001:issues.append(r+'_LABEL')
    outline,=items(pcb,'POLY')
    path=outline[1]['path']
    vals=[v for v in path if type(v) in (float,int)]
    corners=[(round(x*.0254,3),round(y*.0254,3)) for x,y in zip(vals[::2],vals[1::2])]
    w=d['board']['width']
    if outline[1]['layerId']!=11 or len(corners)!=5 or corners[0]!=corners[-1] or set(corners)!={(0,0),(w,0),(w,-height),(0,-height)}:issues.append('OUTLINE')
    pours={i for i,_ in items(pcb,'POUR')}
    filled={json.loads(i)[1] for i,v in items(pcb,'POURED') if v.get('pourFill')}
    if pours!=filled:issues.append('NO_FRESH_FILL_RECORDS')
    ok=not issues and report['netCheck']=='MATCH'
    report.update(attributeDelta=diff,fileCheck='MATCH' if ok else 'REVIEW',
                  decision='PENDING_NATIVE_DRC' if ok else 'BLOCKED',release=False,nativeDRC='UNKNOWN')
    return report

if __name__=='__main__':
    try:
        n,f,p,e=sys.argv[1:]
        r=check73(n,Path(f),Path(p),Path(e))
    except (ArithmeticError,KeyError,ValueError,TypeError,AttributeError,OSError,IndexError,zipfile.BadZipFile) as err:
        r=dict(fileCheck='UNKNOWN',decision='BLOCKED',nativeDRC='UNKNOWN',reason=str(err)[:180],release=False)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    sys.exit(0 if r['fileCheck']=='MATCH' else 2)
