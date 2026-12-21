"""Audit sheet pin ownership as well as the board. Supported single-sheet cases only."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage86'))
from native86 import *
from batch86 import batch as replay86
CASES=('BUS4','ADC4','BUS6','ADC6')
ROLES={'input':'IN','output':'OUT','passive':'Passive','bidirectional':'BI','open_collector':'Open Collector','power_out':'Power','power_in':'Power'}

def children(doc,i):
    return unique((v['key'],v['value']) for _,v in items(doc,'ATTR') if v.get('parentId')==i)
def pins(sym):
    return unique((a['Pin Number'],(v,a)) for k,v in items(sym,'PIN') for a in [children(sym,k)])
def point(x,y):return round(x,4),round(y,4)
def sheet(doc,d,bindings):
    s=page(doc);b=d['board'];want=expected(b)
    refsById=refs(s)
    comps=unique((refsById[i],(i,v)) for i,v in items(s,'COMPONENT') if refsById[i])
    check(set(comps)==set(bindings)==set(d['placement']),'SHEET_COMPONENTS')
    ends={};wires=unique(items(s,'WIRE'))
    labels=unique((q['parentId'],q) for _,q in items(s,'ATTR') if q['key']=='NET')
    segments=unique((v['lineGroup'],v) for _,v in items(s,'LINE'))
    check(set(wires)==set(labels)==set(segments) and len(wires)==len(want),'WIRE_COVERAGE')
    spans=[]
    for i,v in segments.items():
        a=point(v['startX'],v['startY']);z=point(v['endX'],v['endY']);label=labels[i]
        check(a[1]==z[1] and abs(a[0]-z[0])==25 and label['valueVisible'] and point(label['x'],label['y'])==z,'LABEL_ENDPOINT')
        check(a not in ends,'DUPLICATE_ENDPOINT')
        ends[a]=label['value'];spans.append((a[1],min(a[0],z[0]),max(a[0],z[0])))
    spans.sort()
    for a,b2 in zip(spans,spans[1:]):check(a[0]!=b2[0] or a[2]<b2[1],'WIRE_OVERLAP')
    found={}
    for part in b['parts']:
        r=part['ref'];i,v=comps[r];a=children(s,i);e=bindings[r]
        check(all(a[k]==e[k] for k in ('Unique ID','Name','Symbol','Device','Supplier','Nominal','Value')) and v['attrs']['Unique ID']==a['Unique ID'],'SOURCE_ID '+r)
        check(a['Value']==part['mpn'] and a['Nominal']==part['value'] and a['Supplier']==part['supplier'],'PART_VALUE '+r)
        (_,device),=items(doc['DEVICE',a['Device']],'META');fields=device['attributes']
        check(all(fields[k]==e[k] for k in ('Symbol','Footprint','Name','Supplier','Nominal','Value')) and fields['Add into BOM']=='yes','DEVICE_LINK '+r)
        check(fields['Origin Footprint']=='CostPilot:'+part['footprint'] and 'Channel ID' not in fields,'DEVICE_PROPERTY '+r)
        check(v['rotation']==0 and not v['isMirror'] and point(v['x'],v['y'])==tuple(round(q/1.27)*5 for q in b['sheet'][r]),'SCH_POSE '+r)
        pm=pins(doc['SYMBOL',a['Symbol']])
        check(set(pm)=={q['id'] for q in part['pads']},'PIN_SET '+r)
        for q in part['pads']:
            k=r+'.'+q['id'];p,pf=pm[q['id']]
            check(pf['Pin Type']==ROLES[q.get('role','passive')] and pf['Pin Name']==q['name'],'PIN_ROLE '+k)
            loc=point(v['x']+p['x'],v['y']+p['y'])
            check(loc in ends and ends[loc]==want[k],'PIN_CONNECTION '+k)
            found[k]=ends.pop(loc)
    check(not ends and found==want,'NETLIST')
    return dict(partCount=len(comps),wireCount=len(found),pinNet='MATCH')
def verify87(base,name):
    check(name in CASES,'CASE')
    row=read(base/'registry.json')['cases'][name];p=base/'projects'/('CP87_'+name+'.epro2')
    r=base/'proof'/name/'routes.json'
    check(sha(p)==row['sha256'] and title(p)==p.stem and sha(r)==row['routesSHA'],'SOURCE')
    doc=docs(p);d=read(r);bindings=row['bindings']
    check(d['board']['name']+str(d['layers'])==name and d['release'] is False,'PLAN')
    a=geometry(doc,d,bindings,filled=False)
    check(a==row['counts'],'COUNTS')
    return dict(board=a,schematic=sheet(doc,d,bindings))
def review86(base,ret):
    report=replay86(base,ret)
    check(json.loads(json.dumps(report))==read(ret/'check.json'),'REPLAY_MISMATCH')
    results={}
    for n,g in report['groups'].items():
        check(g['decision']=='FILES_MATCH_PENDING_WEB_EVIDENCE' and not g['issues'],'BLOCKED '+n)
        r=read(base/'proof'/n/'routes.json')
        results[n]=dict(geometry=g['after'],channels=g['nativeChannelMatches'],images=g['screenshotsOrPDF'],fileCheck=g['decision'],enet=g['pins']['netCheck'])
        if n.startswith('NODE'):
            entry=read(base/'registry.json')['cases'][n]
            for phase in ('before','after'):
                results[n][phase+'Sheet']=sheet(docs(ret/n/(phase+'.epro2')),r,entry['bindings'])
    return dict(results=results,source='Native DRC 0/0 per operator, no panel captures',release=False)
if __name__=='__main__':
    base=Path(sys.argv[1])
    if len(sys.argv)==3:print(json.dumps(review86(base,Path(sys.argv[2])),indent=2))
    else:
        for n in CASES:print(n,verify87(base,n))
        print('FILES_MATCH, web NOT_RUN, release=false')
