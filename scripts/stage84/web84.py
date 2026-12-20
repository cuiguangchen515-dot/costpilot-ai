"""Direct import only. No edits, name translation, channel synthesis or repair."""
from audit84 import *
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stage82'))
from bridge import docs,pcb_of,items,attrs,parts,net_profile,check_symbols,delta,unique
from native import compare
def rail_map(p,want):
    sheet=(p/'review.kicad_sch').read_text()
    found=re.findall(r'\(symbol \(lib_id "Rail:(\w+)"\) \(at ([\d.]+) ([\d.]+) 0\) \(unit 1\) \(in_bom no\) \(on_board no\) [^\n]*\n +\(property "Reference" "(#PWR\d{3})"',sheet)
    check(Counter(n for n,x,y,r in found)==Counter(want.values()),'RAIL_REFERENCE')
    return unique((r,(n,float(x),float(y))) for n,x,y,r in found)

def observe(root,case,f,*,trial=None,title_prefix=None):
    check(case in CASES,'CASE')
    d=read(root/'proof'/case/'routes.json')
    b=d['board'];n=d['layers'];h=b['height']
    a=f/'before.epro2';p=f/'after.epro2';e=f/'schematic.enet'
    report=dict(name=case,release=False,nativeDRC='UNKNOWN',decision='BLOCKED',issues=[])
    issues=report['issues']
    def test(value,msg):
        if not value:issues.append(msg)
    try:
        profile=net_profile(e);report['source']=profile
        test(profile['profile']=='SCH_FIELDS_PRESENT','SCHEMATIC_ENET_REQUIRED')
        def title(path):
            with zipfile.ZipFile(path) as z:return json.loads(z.read('project2.json'))['title']
        name=title(p);prefix=title_prefix or ('CP85_'+trial if trial else 'CP84_'+case)
        check(name==title(a) and (name==prefix or name.startswith(prefix+'_')),'TITLE')
        x=docs(a);y=docs(p)
        for k in ('PCB','SCH_PAGE'):
            check({u for t,u in x if t==k}=={u for t,u in y if t==k},'DOC_DRIFT')
        before=pcb_of(x);pcb=pcb_of(y)
        for k in ('COMPONENT','POLY','VIA','LINE','PAD_NET','POUR'):
            test(unique(items(before,k))==unique(items(pcb,k)),'DRIFT_'+k)
        want=expected(b)
        if n>2 and not trial:want={k:'/'+v for k,v in want.items()}
        r=compare(case,p,e,pin_map=want)
        report.update(beforeSHA=sha(a),evidence=r,title=name)
        test(r['netCheck']=='MATCH','PIN_OR_NET_NAME')
        table=attrs(pcb);en=parts(e)
        check(set(en)==set(table)==set(d['placement']),'PART_SET')
        report['missingChannels']=profile['missingChannels']
        if profile['profile']=='SCH_FIELDS_PRESENT':
            rails=rail_map(root/'proof'/case,want) if case=='LDO2' else {}
            report['symbols']=check_symbols(p,e,rails=rails)
            report['railCount']=len(rails)
            report['attributeDelta']=delta(pcb,en)
            test(not report['attributeDelta'],'ATTRIBUTE_DIFF')
            test(len({s['Channel ID'] for s in en.values()})==len(en),'CHANNEL_IDS')
        def pt(x,y):return (round(x*.0254,3),round(h+y*.0254,3))
        def pos(a):return tuple(round(v,3) for v in a)
        for part in b['parts']:
            ref=part['ref'];v,t=table[ref];s=en[ref];q=d['placement'][ref]
            test(pt(v['x'],v['y'])==pos((q['x'],q['y'])) and v['angle']%360==q['angle']%360 and v['layerId']==1,ref+'_POSE')
            test(t.get('Device')==s.get('Device') and t.get('Footprint')==s.get('Footprint') and ('FOOTPRINT',s.get('Footprint')) in y,ref+'_LINK')
            test(s.get('Value')==part['mpn'] and t.get('Nominal')==s.get('Nominal')==part['value'] and t.get('Supplier')==s.get('Supplier')==part['supplier'],ref+'_MPN')
            test(s.get('Add into BOM')==s.get('Convert to PCB')=='yes',ref+'_ASSEMBLY')
        layers={json.loads(i)[1]:v for i,v in items(pcb,'LAYER') if v.get('use') and v['layerType'] in ('TOP','BOTTOM','SIGNAL','POWER','PLANE')}
        phys={json.loads(i)[1]:v['zIndex'] for i,v in items(pcb,'LAYER_PHYS')}
        ids=sorted(layers,key=lambda k:phys.get(k,999))
        report['layerOrder']=[(k,layers[k]['layerName'],phys.get(k)) for k in ids]
        check(len(ids)==n and ids[0]==1 and ids[-1]==2 and all(k in phys for k in ids) and len(set(phys[k] for k in ids))==n,'STACK')
        pre='' if n==2 or trial else '/'
        planes=[(ids[0],pre+'GND'),(ids[-1],pre+'GND')]
        if n>=4:planes.extend([(ids[1],pre+'GND'),(ids[-2 if n==4 else 3],pre+'VCC')])
        if n==6:planes.append((ids[4],pre+'GND'))
        actual=items(pcb,'POUR')
        report['pours']=[(q['layerId'],q['netName']) for _,q in actual]
        test(sorted(report['pours'])==sorted(planes),'PLANE_MAP')
        test({i for i,_ in actual}=={json.loads(i)[1] for i,q in items(pcb,'POURED') if q.get('pourFill')},'FILL_MISSING')
        def line(net,layer,w,u,v):return net,layer,round(w,4),tuple(sorted((u,v)))
        target=Counter(line(pre+t['net'],[1,2,ids[2] if n==6 else -1][t['layer']],t['width'],pos(u),pos(v)) for t in d['traces'] for u,v in zip(t['points'],t['points'][1:]))
        got=Counter(line(q['netName'],q['layerId'],q['width']*.0254,pt(q['startX'],q['startY']),pt(q['endX'],q['endY'])) for _,q in items(pcb,'LINE'))
        test(got==target,'TRACE_DIFF')
        via=Counter((q['netName'],pt(q['centerX'],q['centerY']),round(q['holeDiameter']*.0254,3),round(q['viaDiameter']*.0254,3)) for _,q in items(pcb,'VIA'))
        test(via==Counter((pre+v['net'],pos(v['at']),.52,.86) for v in d['vias']),'VIA_DIFF')
        if not issues:report['decision']='PENDING_NATIVE_DRC_AND_LOGS'
    except Exception as exc:issues.append(type(exc).__name__+' '+str(exc)[:150])
    return report
if __name__=='__main__':
    report=observe(Path(__file__).resolve().parents[2],sys.argv[1],Path(sys.argv[2]))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    sys.exit(2 if report['issues'] else 0)
