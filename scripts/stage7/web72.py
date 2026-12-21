"""Offline checks on exported S7 web projects. Never infer the editor's DRC from eNet."""
import sys,json,zipfile,math
from collections import Counter
from pathlib import Path
from native import compare,docs,items,props,unique,check,pins,sha
def audit(n,folder,project,netlist,*,pin_map=None):
    result=compare(n,project,netlist,pin_map=pin_map)
    d=json.loads((folder/'routes.json').read_bytes())
    check(d['name']==n and d['board']['name']==n,'WRONG_SAMPLE')
    pcbdata=docs(project)
    def only(k):
        x,=[r for (t,_),r in pcbdata.items() if t==k]
        return x
    pcb=only('PCB');page=only('SCH_PAGE')
    def comp(rows):
        return unique((props(rows,i)['Designator'],(c.get('attrs',{}),unique((p['key'],p['value']) for _,p in items(rows,'ATTR') if p.get('parentId')==i)))
                      for i,c in items(rows,'COMPONENT') if props(rows,i).get('Designator'))
    sc=comp(page);pc=comp(pcb)
    raw=json.loads(netlist.read_bytes())
    en=unique((v['props']['Designator'],(i,v['props'])) for i,v in raw['components'].items())
    issues=[];obs=[];rows=[]
    def test(ok,msg):
        if not ok:issues.append(msg)
    def link(doc,uid):return bool(uid and (doc,uid) in pcbdata)
    names=set((pins(n) if pin_map is None else pin_map).values())
    test(set(en)==set(pc)==set(sc)=={p['ref'] for p in d['board']['parts']},'PART_SET')
    test({json.loads(i)[1] for i,_ in items(pcb,'NET')}==names,'NET_SET_PCB')
    test(set(raw['designRule']['netRule'])==names,'NET_SET_ENET')
    for part in d['board']['parts']:
        r=part['ref'];key,e=en[r];pa,p=pc[r];sa,s=sc[r]
        test(key and key==e.get('Unique ID')==pa.get('Unique ID')==s.get('Unique ID',sa.get('Unique ID')),r+'_UID')
        test(link('DEVICE',e.get('Device')) and s.get('Device')==p.get('Device')==e.get('Device'),r+'_DEVICE')
        test(link('SYMBOL',e.get('Symbol')) and s.get('Symbol')==e.get('Symbol'),r+'_SYMBOL')
        dev=items(pcbdata['DEVICE',e['Device']],'META')[0][1]['attributes']
        test(link('FOOTPRINT',e.get('Footprint')) and (s.get('Footprint') or dev.get('Footprint'))==p.get('Footprint')==e['Footprint'],r+'_FOOTPRINT')
        test(e.get('Value')==s.get('Value')==part['mpn'],r+'_VALUE')
        test(p.get('Nominal')==e.get('Nominal')==s.get('Nominal')==part['value'],r+'_NOMINAL')
        test(p.get('Supplier')==e.get('Supplier')==s.get('Supplier')==part['supplier'],r+'_SUPPLIER')
        if p.get('Name')!=e.get('Name'):obs.append(r+'_NAME_DIFF')
        if pa.get('Channel ID')!=e.get('Channel ID'):obs.append(r+'_CHANNEL_DIFF')
        rows.append(dict(ref=r,mpn=e.get('Value'),nominal=e.get('Nominal'),schName=e.get('Name'),pcbName=p.get('Name'),uid=key))
    via=items(pcb,'VIA')
    def pos(x,y):return (round(x,3),round(y,3))
    def xy(v,prefix):
        return pos(v[prefix+'X']*.0254,d['board']['height']+v[prefix+'Y']*.0254)
    test(Counter((v['netName'],xy(v,'center')) for _,v in via)==Counter((v['net'],pos(*v['at'])) for v in d['vias']),'VIA_XY_NET')
    rule,=[a['ruleContext'] for i,a in items(pcb,'RULE') if json.loads(i)[1:]==['RADIUS','viaSize']]
    failures=[]
    for i,v in via:
        hole,outer=v['holeDiameter'],v['viaDiameter']
        test(abs(hole*.0254-d['hole'])<.0001 and abs(outer*.0254-d['viaSize'])<.0001,'VIA_SIZE_'+i)
        if not (rule['minInner']*2<=hole<=rule['maxInner']*2 and rule['minRadius']*2<=outer-hole<=rule['maxRadius']*2):failures.append(i)
    test(not failures,'VIA_RULE')
    def segment(net,layer,width,a,b):return net,layer,round(width,4),tuple(sorted((a,b)))
    expected=Counter(segment(t['net'],t['layer']+1,t['width'],pos(*a),pos(*b)) for t in d['traces'] for a,b in zip(t['points'],t['points'][1:]))
    actual=Counter(segment(t['netName'],t['layerId'],t['width']*.0254,xy(t,'start'),xy(t,'end')) for _,t in items(pcb,'LINE'))
    test(actual==expected,'COPPER_LINES')
    test(sorted((v['layerId'],v['netName']) for _,v in items(pcb,'POUR'))==[(1,'GND'),(2,'GND')] and result['fills']==2,'GND_POURS')
    passive=sum(1 for (t,u),r in pcbdata.items() if t=='SYMBOL' and any(m.get('title')=='g_passive' for _,m in items(r,'META')))
    result.update(components=rows,observations=obs,passiveSymbols=passive,issues=issues,viaRuleFailures=failures,
        minHoleMil=2*rule['minInner'],minRingMil=rule['minRadius'],holeMM=d['hole'],outerMM=d['viaSize'],
        fileCheck='REVIEW' if issues or result['diff'] else 'MATCH',decision='BLOCKED' if issues or result['diff'] else 'PENDING_NATIVE_DRC')
    return result
if __name__=='__main__':
    try:
        n,folder,project,netlist=sys.argv[1:]
        r=audit(n,Path(folder),Path(project),Path(netlist))
    except (ArithmeticError,KeyError,ValueError,TypeError,AttributeError,OSError,IndexError,zipfile.BadZipFile) as e:
        r=dict(fileCheck='UNKNOWN',decision='BLOCKED',nativeDRC='UNKNOWN',reason=str(e)[:200],release=False)
    print(json.dumps(r,indent=2,ensure_ascii=False))
    sys.exit(0 if r['fileCheck']=='MATCH' else 2)
