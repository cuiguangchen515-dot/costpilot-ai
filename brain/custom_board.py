"""Customer supplied low speed connectivity. No inferred pin order, no placement table keyed by reference."""
import base64,csv,io,json,re,zipfile
from math import hypot
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import pcb_design as bd,pcb_router as rt,sheet_native as sn,review_gerber as ger
import delivery as de,stock_quote as stock
from intake_files import need,InputError
from providers import strict
import part_candidates as catalog, aht20_model
import module_bench as bench, board_quality as quality

HEADER='ref,value,package,pins,x,y,angle'
# Pad coordinates: top view, Y up relative to package, units mm. Review footprints only.
def lands(pkg):
    pairs={'0402':(.52,.55,.6),'0603':(.825,.8,.95),'0805':(.95,1,1.35),
           '1206':(1.45,1.3,1.8),'SOD123':(1.65,1.1,1.3),'SW2':(2.1,1.2,1.6)}
    if pkg in pairs:
        d,w,h=pairs[pkg]
        return [(1,-d,0,w,h),(2,d,0,w,h)]
    if pkg=='SOT23':return [(1,-1.3,.95,1.1,.6),(2,-1.3,-.95,1.1,.6),(3,1.3,0,1.1,.6)]
    if pkg=='SOT23-5':return [(1,-1.3,.95,1.1,.6),(2,-1.3,0,1.1,.6),(3,-1.3,-.95,1.1,.6),(4,1.3,-.95,1.1,.6),(5,1.3,.95,1.1,.6)]
    if pkg=='AHT20':return sn.pkg.pattern({'ref':'U1','value':'AHT20'})[1]
    if re.fullmatch(r'HDR(?:[2-9]|1[0-2])',pkg):
        n=int(pkg[3:])
        return [(i+1,(i-(n-1)/2)*2.54,0,1.7,1.7,1,1) for i in range(n)]
    m=re.fullmatch(r'(DIP|SOIC|TSSOP)(8|14|16)',pkg)
    need(m,'未建模封装 '+pkg+'。请核对封装代码，不会自动代换。')
    half=int(m[2])//2
    x,pitch,wh={'DIP':(3.81,2.54,(1.7,1.7,.9,.9)),'SOIC':(2.7,1.27,(1.5,.6)),
                'TSSOP':(2.85,.65,(1.4,.38))}[m[1]]
    return [(i+1 if j<0 else 2*half-i,j*x,round(((half-1)/2-i)*pitch,5),*wh)
            for j in (-1,1) for i in range(half)]

def enet(text):
    raw=strict(text.lstrip('\ufeff'))['components']
    need(type(raw)==dict and 1<=len(raw)<=40,'只导入 1–40 个器件的专业版 .enet。')
    lines=[HEADER.split(',')];notes=[]
    for obj in raw.values():
        p=obj['props'];ref=p['Designator']
        need(re.fullmatch('[A-Z]{1,3}[1-9][0-9]{0,2}',ref),'请先在专业版整理位号。')
        pins=obj['pinInfoMap']
        need(1<=len(pins)<=24 and set(pins)=={str(i+1) for i in range(len(pins))},ref+' · 仅支持连续数字引脚，请按数据手册手工映射。')
        names=[]
        for i in range(len(pins)):
            k=str(i+1);pin=pins[k]
            need(pin['number']==k and type(pin['net'])==str and (not pin['net'] or
                (re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_+.-]{0,11}',pin['net']) and pin['net']!='NC')),
                ref+'.'+k+' · 网络名或引脚序号需人工映射。')
            names.append(pin['net'] or '?')
        label=p.get('Origin Footprint','')
        # Never infer an unknown physical footprint merely from a pin count.
        pkg=label[14:] if label.startswith('CostPilot:GEN_') else '?'
        if pkg!='?' and 'Value' in p and 'Nominal' in p:
            need(p['Value']==p['Nominal'],ref+' · Value 与 Nominal 不一致，请确认原理图参数。')
        if pkg=='?' or '?' in names:notes.append(ref+' · '+label+' 请确认封装及空脚')
        lines.append([ref,p.get('Nominal') or p['Value'],pkg,' '.join(names),'','',''])
    return dict(csv=de.csv_file(lines).decode('utf-8-sig'),warnings=notes)

def parse(spec):
    need(type(spec)==dict and set(spec)=={'csv','width','height','qty'},'请明确板宽、板高、批量和接线表。')
    size=(spec['width'],spec['height'])
    need(all(type(v)==int and 18<=v<=90 for v in size) and size[0]*size[1]<=5000,'支持边长 18–90 mm 的整数矩形板，面积不超过 5000 mm²。')
    need(type(spec['qty'])==int and 0<spec['qty']<=100000,'数量应为 1–100000 块。')
    text=spec['csv'];need(type(text)==str and 1<=len(text)<=32000,'接线表为空或过大。')
    rows=csv.reader(io.StringIO(text.strip().lstrip('\ufeff')),strict=True)
    head=next(rows,[])
    need(head==HEADER.split(',') or head==['位号','型号','封装','引脚网络','X','Y','角度'],'需要 CSV 表头 '+HEADER)
    parts=[];nets=defaultdict(list);refs=set();upper={}
    for j,r in enumerate(rows,2):
        if not r:continue
        need(len(r)==7,'第 '+str(j)+' 行需 7 列，未锁位置保留空列。')
        ref,val,pkg,pintext,x,y,ang=[v.strip() for v in r]
        need(re.fullmatch(r'(?:U|R|C|D|L|Q|J|F|SW|BZ)[1-9]\d{0,2}',ref) and ref not in refs,'第 '+str(j)+' 行位号非法或重复 · '+ref)
        refs.add(ref)
        need(re.fullmatch(r'[\wµΩ][\wµΩ ./+%-]{0,22}',val),ref+' · 型号值不合法或过长。')
        pads=lands(pkg);tokens=pintext.split()
        need(len(tokens)==len(pads),ref+' · '+pkg+' 需要 '+str(len(pads))+' 个脚，按编号依次填写。')
        pins=[]
        for i,t in enumerate(tokens,1):
            label,name=t.split(':',1) if ':' in t else (str(i),t)
            where=ref+'.'+str(i)
            need(re.fullmatch(r'[a-zA-Z0-9_+.-]{1,9}',label) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_+.-]{0,11}',name),
                 where+' · 需明确网络名，确认悬空请填 NC。')
            need(upper.setdefault(name.upper(),name)==name and (name.upper()!='NC' or name=='NC'),where+' · 同名网络大小写冲突。')
            if name!='NC':nets[name].append(where)
            pins.append(dict(num=str(i),label=label,net='' if name=='NC' else name,ncReason='用户指定未接' if name=='NC' else ''))
        connected=[p['net'] for p in pins if p['net']]
        need(connected and (len(pins)!=2 or len(set(connected))==2),ref+' · 存在孤立器件、二脚同网或悬空。')
        if val.upper()=='AHT20-F':
            need(pkg=='AHT20' and ref.startswith('U') and val=='AHT20-F',ref+' · 请使用 AHT20-F 与 AHT20 六脚评审封装。')
            need([pin['label'] for pin in pins[1:5]]==['VDD','SCL','SDA','GND'],ref+' · AHT20-F 第 2–5 脚请依次标注 VDD、SCL、SDA、GND。')
        if pkg=='AHT20':need(not pins[0]['net'] and not pins[5]['net'] and all(p['net'] for p in pins[1:5]),ref+' · AHT20 需保留 1、6 脚 NC。')
        need((not x and not y and not ang) or (all(re.fullmatch(r'\d{1,2}(?:\.\d{1,3})?',k) for k in [x,y]) and ang in ('','0','90','180','270')),
             ref+' · 锁位请同时填 X、Y，角度为 0/90/180/270。')
        fixed=(float(x),float(y),int(ang or 0)) if x else None
        kind={'R':'res','C':'cap'}.get(ref[0],'block') if len(pads)==2 else 'block'
        parts.append(dict(ref=ref,value=val,package='GEN_'+pkg,kind=kind,pins=pins,landCount=len(pads),
                          packageStatus='REVIEW',lands=pads,fixed=fixed))
    need(2<=len(parts)<=40 and sum(len(a['pins']) for a in parts)<=150,'此版支持 2–40 个器件，最多 150 个焊盘。')
    for name,points in nets.items():need(len(points)>=2,'单端网络 '+name+' · '+points[0]+'，请补齐连接。')
    need(len(nets)>=2,'至少需要两个有效网络。')
    return size,parts,dict(nets)

def place(parts,size):
    width,height=size
    placed=[];allpads=[];anchors=defaultdict(list)
    freq=Counter(p['net'] for a in parts for p in a['pins'] if p['net'])
    sensor_refs={a['ref'] for a in parts if a['value']=='AHT20'}
    def bypass(a):
        return sensor_refs and a['value']=='10u' and a['package']=='GEN_0805' and a['ref'].startswith('C') and {p['net'] for p in a['pins']}=={'V33','GND'}
    def order(a):
        weight=sum(1/freq[p['net']] for p in a['pins'] if anchors.get(p['net']))
        priority=0 if a['ref'] in sensor_refs else 1 if bypass(a) else 2
        return (not bool(a['fixed']),priority if any(bypass(k) for k in parts) else 2,-weight,-len(a['pins']),a['ref'])
    remaining=list(parts)
    while remaining:
        a=min(remaining,key=order);remaining.remove(a);ref=a['ref']
        options=[]
        for angle in ([a['fixed'][2]] if a['fixed'] else [0,90,180,270]):
            pads=rt.padset(a,(0,0,angle))
            dx=max(abs(p['x'])+p['w']/2 for p in pads)+.45
            dy=max(abs(p['y'])+p['h']/2 for p in pads)+.45
            near=[(p,anchors[p['net']],1/freq[p['net']]) for p in pads if anchors.get(p['net'])]
            if a['fixed']:coords=[a['fixed'][:2]]
            else:coords=((x,y) for x in range(2,width,2) for y in range(2,height,2))
            close=[(p,q) for p in pads if p['net']=='V33' for q in allpads
                   if q['ref'] in sensor_refs and q['num']=='2' and q['net']=='V33'] if bypass(a) else []
            best=None
            for x,y in coords:
                box=(x-dx,y-dy,x+dx,y+dy)
                if min(x-dx,y-dy,width-x-dx,height-y-dy)<.32 or any(rt.apart(box,k['box'])<1.6 for k in placed):continue
                score=(abs(x-width/2)+abs(y-height/2))*.095
                if close:score+=8*min(hypot(x+p['x']-q['x'],y+p['y']-q['y']) for p,q in close)
                if ref.startswith('J'):score+=2*min(x-dx,y-dy,width-x-dx,height-y-dy)
                for p,points,m in near:
                    score+=m*min(abs(x+p['x']-u)+abs(y+p['y']-v) for u,v in points)
                if best is None or score<best[0]:best=score,(x,y,angle),box
            if best:options.append(best)
        need(options,ref+' · 无足够器件间距，检查锁位或增大板框。')
        _,pos,box=min(options)
        ps=rt.padset(a,pos)
        for p in ps:
            if p['net']:anchors[p['net']].append((p['x'],p['y']))
        allpads.extend(ps)
        placed.append(dict(ref=ref,x=pos[0],y=pos[1],angle=pos[2],value=a['value'],package=a['package'],
                    map={p['num']:p['net'] for p in a['pins']},box=box))
    byref={a['ref']:a for a in placed}
    ordered=[byref[a['ref']] for a in parts]
    bd.labels(ordered,allpads,size,None)
    return ordered,allpads

EXAMPLES=[
 dict(title='RC 采样滤波',width=32,height=22,qty=100,csv=HEADER+"""
J1,INPUT,HDR2,IN GND,4,11,90
R1,1k,0603,IN OUT,,,
C1,100n,0603,OUT GND,,,
J2,OUTPUT,HDR2,OUT GND,28,11,90"""),
 dict(title='I2C 温湿度接口',width=38,height=25,qty=100,csv=HEADER+"""
J1,I2C,HDR4,V33 GND SCL SDA,4,12,90
U1,AHT20,AHT20,NC VDD:V33 SCL:SCL SDA:SDA GND:GND NC,,,
R1,RS-03K4701FT,0603,V33 SDA,,,
R2,RS-03K4701FT,0603,V33 SCL,,,
C1,10u,0805,V33 GND,,,"""),
 dict(title='双路指示与开关',width=46,height=30,qty=100,csv=HEADER+"""
J1,CONTROL,HDR4,V33 GND A B,4,15,90
R1,1k,0603,A GA,,,
R2,100k,0603,GA GND,,,
Q1,NMOS-GSD,SOT23,G:GA S:GND D:KA,,,
D1,LED-KA,0805,K:KA A:LA,,,
R3,1k,0603,V33 LA,,,
R4,1k,0603,B GB,,,
R5,100k,0603,GB GND,,,
Q2,NMOS-GSD,SOT23,G:GB S:GND D:KB,,,
D2,LED-KA,0805,K:KB A:LB,,,
R6,1k,0603,V33 LB,,,
C1,100n,0603,V33 GND,,,""")]
def modules(keys):
    need(type(keys)==list and 1<=len(keys)<=4+len(bench.GROUPS) and all(type(x)==str and x in ('rc','sensor','led','uart',*bench.GROUPS) for x in keys)
         and len(set(keys))==len(keys),'请勾选需要的模块。')
    if any(k in bench.GROUPS for k in keys):
        old=[k for k in keys if k not in bench.GROUPS]
        return bench.extend(keys,HEADER,modules(old)['csv'].splitlines()[1:] if old else [])
    ports=['V33','GND'];rows=['C1,100n,0603,V33 GND,,,']
    if 'rc' in keys:
        ports+=['AIN','FILT']
        rows+=['R1,1k,0603,AIN FILT,,,','C2,100n,0603,FILT GND,,,']
    if 'sensor' in keys:
        ports+=['SCL','SDA']
        rows+=['U1,AHT20,AHT20,NC VDD:V33 SCL:SCL SDA:SDA GND:GND NC,,,',
               'R2,RS-03K4701FT,0603,V33 SDA,,,','R3,RS-03K4701FT,0603,V33 SCL,,,','C3,10u,0805,V33 GND,,,']
    if 'led' in keys:
        ports+=['EN']
        rows+=['R4,1k,0603,EN GATE,,,','R5,100k,0603,GATE GND,,,','Q1,NMOS-GSD,SOT23,G:GATE S:GND D:KLED,,,',
               'D1,LED-KA,0805,K:KLED A:ALED,,,','R6,1k,0603,V33 ALED,,,']
    if 'uart' in keys:
        ports+=['TX','RX']
        rows+=['R7,100R,0603,TX OUT,,,','R8,100R,0603,RX IN,,,','J2,UART-HDR,HDR3,IN OUT GND,49,17,90']
    header='J1,HOST,HDR'+str(len(ports))+','+' '.join(ports)+',5,17,90'
    return dict(width=54,height=34,qty=100,csv='\n'.join([HEADER,header]+rows))

def digest(spec):
    # Keep the previous AHT20-F RFQ stable. Invalidate older AHT20 layouts/quotes.
    if any(len(row)>1 and row[1].strip()=='AHT20' for row in csv.reader(io.StringIO(spec['csv']))):
        return de.sha(de.pack(dict(input=spec,routing='AHT20_OUTWARD_1')))
    return de.sha(de.pack(spec))
def contents(raw,limit,count):
    safe=de.unzip(raw,limit,count)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return {n:safe[n.casefold()] for n in z.namelist()}

def compare_content(given,files,board,parts):
    # Retain the strict byte check separately. Only canonical references to the
    # received nested archive and the unmodified old quote template may differ.
    received=contents(given,10_000_000,len(files))
    need(received.keys()==files.keys(),'评审包文件列表不同。')
    doc='Project/'+board['filename']
    actual=received[doc]
    need(contents(actual,6_000_000,2)==contents(files[doc],6_000_000,2),'原生工程内部文件变化。')
    expected=dict(files)
    expected[doc]=actual
    expected['Reports/board.json']=de.pack(dict(board,sha256=de.sha(actual)))
    path='Tables/quotes.json'
    old=received[path]!=files[path]
    if old:
        prior=de.pack(stock.template(board['digest'],board['qty'],parts,r3=True))
        expected[path]=prior if received[path]==prior else de.pack(stock.template(board['digest'],board['qty'],parts,legacy=True))
    expected['SHA256SUMS']=''.join(de.sha(v)+'  '+k+'\n' for k,v in sorted(expected.items()) if k!='SHA256SUMS').encode()
    for k in sorted(expected):
        if k!='SHA256SUMS':need(received[k]==expected[k],'评审文件变化 · '+k)
    need(received['SHA256SUMS']==expected['SHA256SUMS'],'评审包清单不一致。')
    return dict(digest=board['digest'],files=len(files),receivedSHA256=de.sha(given),
                legacyQuote=old,engineering='MATCH',byteMatch=given==de.zip_files(files))

def electrical_input(parts):
    # module_bench models the normalized netlist, not placement or copper.
    return [dict(ref=a['ref'],value=a['value'],package=a['package'],
                 map={p['num']:p['net'] for p in a['pins']}) for a in parts]

def check_electrical(model,pin):
    sim=bench.simulate(dict(parts=model,digest=pin),modules)
    if sim['status'] not in ('NO_MODEL','PASS','PARTIAL'):
        why={'NOT_INSTALLED':'未安装 ngspice，请配置 NGSPICE_BIN 后重试','ENGINE_ERROR':'ngspice 执行失败'}.get(sim['status'],'超限或缺测 · '+', '.join(sim.get('failed',[])))
        need(False,'电气仿真阻断导出 · '+why)
    return sim

def run(body):
    action=body.get('action')
    if action=='modules':return dict(spec=modules(body.get('modules')))
    if action=='examples':return dict(examples=EXAMPLES)
    if action=='enet':
        need(type(body.get('text'))==str and len(body['text'])<=1000000,'网表过大。')
        return enet(body['text'])
    spec=body['spec']
    try:size,parts,nets=parse(spec)
    except csv.Error as exc:raise InputError('CSV 字段引号异常。') from exc
    pin=digest(spec);title='CP_GEN_'+pin[:12].upper()
    form=stock.template(pin,spec['qty'],parts)
    if action=='stock':return stock.bundle(body,form)
    need(action in ('build','verify','native','compare'),'请指定操作。')
    # Diagnose electrical faults before a value-dependent placement can
    # obscure them. Stock drafts are separate and never authorize export.
    model=electrical_input(parts)
    sim=check_electrical(model,pin)
    # A fixed four-lane maximum keeps large symbols readable.
    loads=[0]*min(4,(len(parts)+3)//4)
    for a in parts:
        col=loads.index(min(loads));a['col']=col;loads[col]+=len(a['pins'])+6
    canvas=sn.layout(parts)
    for j,h in enumerate(canvas['heads']):h['title']='NETLIST   /   '+str(j+1).zfill(2)
    places,pads=place(parts,size)
    zones=[(r['x'],r['y'],r['angle']) for r in places if r['value'] in ('AHT20-F','AHT20')]
    tracks,vias=rt.generate(pads,size,None,zones)
    selection=None
    if not zones and any(a['ref']=='J3' and a['value'].startswith('CP-') for a in places):
        (tracks,vias),selection=quality.improve(pads,size,(tracks,vias))
    absent=sorted(set(nets)-{t['net'] for t in tracks})
    need(not absent,'未完成布线 · 缺少铜线 · '+', '.join(absent)+'。未生成工程。')
    moves=quality.clear_labels(places,pads,vias,size)
    schematic=sn.build(title,parts,canvas)
    doc=bd.make_doc(schematic,places,tracks,vias,title,size)
    with TemporaryDirectory() as tmp:
        fn=Path(tmp)/(title+'.epro2')
        sn.c.bridge.encode(sn.TEMPLATE,doc,fn)
        raw=fn.read_bytes()
    board=bd.audit(sn.c.bridge.docs(io.BytesIO(raw)),parts,nets,places,size,None)
    board.update(filename=title+'.epro2',sha256=de.sha(raw),digest=pin,antenna=[],nativeERC='NOT_RUN',
        verifiedSavings=None,release=False,scope='CUSTOM_NETLIST',qty=spec['qty'])
    # Reuse the one measurement only for the same audited component map.
    audited=[{k:p[k] for k in ('ref','value','package','map')} for p in board['parts']]
    need(audited==model and sim['board']==pin,'回读器件与仿真输入不符，已阻断导出。')
    sensor_report=aht20_model.assess(board)
    if action=='native':
        try:match=de.verify_native(de.blob(body['native'],1500000),de.blob(body['enet'],1000000),raw,parts,board)
        except InputError:raise
        except Exception as e:raise InputError('另存工程与网表格式或引脚不匹配。') from e
        return dict(native=match,digest=pin)
    # Cosmetic metrics, never substitute for clearance or performance testing.
    aligned=sum(any(a is not b and (a['x']==b['x'] or a['y']==b['y']) for b in places) for a in places)
    board['quality']=dict(aligned=aligned,alignmentPercent=round(100*aligned/len(places),1),
        labelBoxes=len(places),vias=len(vias),tracks=len(tracks),lengthMm=board['length'])
    checks=dict(sensor=sensor_report,catalog=catalog.audit(parts),simulation=sim,routing=quality.metrics(board,moves),digest=pin)
    checks['routing']['optimization']=selection
    files,counts=ger.generate(board,parts)
    board['gerber']=counts
    files['Project/'+board['filename']]=raw
    files['Project/input.json']=de.pack(spec)
    files['Project/pins.csv']=spec['csv'].encode('utf-8-sig')
    files['Reports/board.json']=de.pack(board)
    files['Tables/quotes.json']=de.pack(form)
    files['Tables/BOM.csv']=de.csv_file([['位号','型号','候选封装','整批数量']]+
        [[a['ref'],a['value'],a['package'],spec['qty']] for a in parts])
    files['Tables/Pins.csv']=de.csv_file([['位号','脚号','名称','网络','未接说明']]+
        [[a['ref'],p['num'],p['label'],p['net'],p['ncReason']] for a in parts for p in a['pins']])
    files['Tables/Placement.csv']=de.csv_file([['位号','X mm','Y mm','角度']]+
        [[a['ref'],a['x'],round(size[1]-a['y'],5),a['angle']] for a in places])
    files['README.txt']=('双层低速网表评审草案 · '+title+'。原理图和 PCB 同在 Project 内的 .epro2。\\n'
        '按给定脚序生成，只检查网表、封装绑定、图面连通和基本铜间距。未确认物理脚序、额定值、回流或热设计。\\n'
        '锁位输入原点在左上，坐标表和图层原点在左下。候选焊盘仅供评审，未铺铜。\\n'
        '未执行原生 ERC / DRC 或独立 CAM，报价不全，禁止投板。release=false').replace('\\n','\n').encode('utf-8-sig')
    files['SHA256SUMS']=''.join(de.sha(v)+'  '+k+'\n' for k,v in sorted(files.items())).encode()
    archive=de.zip_files(files)
    if action=='compare':
        return dict(comparison=compare_content(de.blob(body['verify'],3_000_000),files,board,parts))
    if action=='verify':
        need(de.blob(body['verify'],3_000_000)==archive,'文件与当前输入重新生成的原包不一致。')
        return dict(checked=dict(digest=pin,sha256=de.sha(archive),files=len(files)))
    return dict(checks=checks,board=board,canvas=canvas,parts=parts,archive=base64.b64encode(archive).decode(),
        nativeFile=base64.b64encode(raw).decode(),sha256=de.sha(archive))
