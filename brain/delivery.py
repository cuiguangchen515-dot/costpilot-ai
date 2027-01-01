"""Deterministic, review-only engineering handoff for mapped CostPilot plans."""
import base64, csv, hashlib, io, json, math, re, zipfile
from collections import Counter
from pathlib import PurePosixPath
import pcb_design as bd
from pcb_design import c, items
import planning, review_gerber
import part_candidates as catalog
from intake_files import need, InputError
from providers import strict

VERSION='1.6.0-preview.4+review.4'
def sha(b):return hashlib.sha256(b).hexdigest()
def pack(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False).encode()
def blob(s,limit):
    need(isinstance(s,str) and len(s)<=limit*4//3+4,'输入附件过大。')
    b=base64.b64decode(s,validate=True)
    need(0<len(b)<=limit,'输入附件为空或过大。')
    return b

def unzip(raw,limit,count):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist()
        need(0<len(rows)<=count and sum(i.file_size for i in rows)<=limit,'压缩包内容超限。')
        files={}
        for i in rows:
            n=i.filename
            need(not (i.flag_bits&1) and n and n==i.orig_filename and len(n)<=250 and
                 not n.startswith('/') and not any(x in n for x in ('\\',':','..','//')) and
                 n.casefold() not in files and i.compress_type in (0,8),'压缩包路径、格式或重名异常。')
            files[n.casefold()]=z.read(i)
        return files

def zip_files(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,content in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,12,30,0,0,0))
            info.create_system=0
            z.writestr(info,content,zipfile.ZIP_DEFLATED,compresslevel=9)
    return out.getvalue()

def csv_file(rows):
    out=io.StringIO(newline='')
    writer=csv.writer(out,quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow(["'"+v if isinstance(v,str) and re.match(r'^[\s\x00-\x1f]*[=+@-]',v) else v for v in row])
    return out.getvalue().encode('utf-8-sig')

def select(q):
    valid=planning.run({'saved':q})['plan']
    need(pack(q)==pack(valid),'历史或价格已变化，请重新保存方案。')
    return valid['alternatives'][valid['state']['tier']]

def evaluate(parts,v):
    # Checks for the whitelisted topologies, not a general electrical solver.
    labels={a['ref']:{p['label']:p['net'] for p in a['pins']} for a in parts}
    def pin(ref,label,net):
        need(labels.get(ref,{}).get(label)==net,
             f'ERC · {ref}.{label} 应接 {net}，请检查方案引脚和供电。')
    for ref,label,net in [('U1','3V3','V33'),('U1','GND','GND'),('U1','EN','EN'),
                          ('U2','FB','FB'),('U2','EN','VIN'),('U3','VDD','V33'),
                          ('U3','GND','GND'),('J3','VCC','V33'),('J3','GND','GND'),
                          ('J1','SH','GND'),('R7','1','CC1'),('R8','1','CC2'),
                          ('R7','2','GND'),('R8','2','GND'),('L1','1','LX'),('L1','2','V33'),
                          ('R3','1','V33'),('R3','2','FB'),('R4','1','FB'),('R4','2','GND')]:
        pin(ref,label,net)
    for row in v['pins']:pin('U1',row['pin'].replace('GPIO','IO'),row['signal'])
    for n,ref in [('SDA','R1'),('SCL','R2')]:
        pin('U3',n,n);pin('J3',n,n);pin(ref,'1','V33');pin(ref,'2',n)
    if 'BZ1' in labels:
        for ref,k,n in [('BZ1','POS','V33'),('BZ1','NEG','BZ_N'),('Q1','S','GND'),
                        ('Q1','G','GATE'),('Q1','D','BZ_N'),('D3','K','V33'),('D3','A','BZ_N')]:
            pin(ref,k,n)
    for a in parts:
        for p in a['pins']:
            need(bool(p['net'])!=bool(p['ncReason']),'ERC · 请核对未接脚 '+a['ref']+'.'+p['num'])
    if v['regulatorA'] is not None:
        need(v['logicMa']<=v['regulatorA']*1000,'U2 · 方案建模负载超过候选额定值，需重新选型。')

def verify_native(raw,enet,original,parts,board):
    contents=unzip(raw,5_000_000,3)
    need('project2.json' in contents and sum(k.endswith('.epru') for k in contents)==1 and
         all(k.endswith('.epru') or k in ('project2.json','image/') for k in contents),'请选择单板专业版 EPRO2 工程。')
    doc=c.bridge.docs(io.BytesIO(raw))
    source=c.bridge.docs(io.BytesIO(original))
    need(set(doc)==set(source),'原生工程与方案文档标识不符，请检查是否跨档。')
    # PCB equality alone cannot catch a stale schematic, especially a changed Value.
    for key,expected_page in source.items():
        if key[0]!='SCH_PAGE':continue
        actual=doc[key]
        need(len(actual)==len(expected_page) and
             Counter(pack(r) for r in actual)==Counter(pack(r) for r in expected_page),
             '原理图页记录与生成版本不一致，请复核参数和连接。')
    pc=c.bridge.pcb_of(doc);before=c.bridge.pcb_of(source)
    need(len(pc)<2000,'原生工程记录超限。')
    empty=[row for row in pc if row[0]=='NET' and json.loads(row[1])==['NET','']]
    need(len(empty)<=1 and all(v['netName'] for t in ['LINE','VIA'] for i,v in items(pc,t)),
         '存在无网络导线、过孔或重复空网络。')
    if empty:pc.remove(empty[0])
    bd.audit(doc,parts,board['nets'],board['parts'],(board['width'],board['height']),board['antenna'])
    need(set(k for k,i,v in pc)==set(k for k,i,v in before),'PCB 记录类别变化，需人工检查。')
    for kind in sorted(set(k for k,i,v in before)):
        need(items(pc,kind)==items(before,kind),f'PCB · {kind} 记录变化，请核对另存前后的布局、走线或规则。')
    raw_table=strict(enet.decode('utf-8-sig'))['components']
    table={v['props']['Designator']:v for v in raw_table.values()}
    need(len(raw_table)==len(table)==len(parts),'原生网表器件数量或位号重复。')
    for i,inst in items(pc,'COMPONENT'):
        attrs=c.children(pc,i);ref=attrs['Designator']
        need(ref in table,'网表缺失器件 · '+ref)
        row=table.pop(ref);props=row['props']
        for k in ['Channel ID','Unique ID','Footprint','Nominal','Device']:
            expected=inst['attrs'][k] if k in ('Channel ID','Unique ID') else attrs[k]
            need(props.get(k)==expected,'网表属性不符 · '+ref+' · '+k)
        if attrs.get('Nominal') and attrs.get('Footprint') and any(
                a['ref']==ref and a['package'].startswith('GEN_') for a in parts):
            need(props.get('Value')==attrs['Nominal'],'网表 Value 与 Nominal 不一致 · '+ref)
        pins=row['pinInfoMap']
        mapping=next(a['map'] for a in board['parts'] if a['ref']==ref)
        need(set(mapping)==set(pins),'网表引脚集合变化 · '+ref)
        for num,net in mapping.items():
            need(pins[num]['number']==num and pins[num]['net']==net,
                 f'网表 · {ref}.{num} 应为 {net or "未接"}，请核对网络并重新导出。')
    return dict(status='MATCH',archive=sha(raw),enet=sha(enet),blankNet=bool(empty))

def difference(q,parts,old):
    last=select(old);now=select(q)
    need(old['design']['sourceDigest']==q['design']['sourceDigest'] and old['design']==q['design'],
         '版本比较只接受同一份确认需求的方案。')
    def table(seq):
        return {a['ref']:(a['value'],a['package'],{p['num']:p['net'] for p in a['pins']}) for a in seq}
    x=table(bd.bind(old)[0]);y=table(parts)
    changed=[];wires=[]
    for r in sorted(x.keys()&y.keys()):
        if x[r][:2]!=y[r][:2]:changed.append(r)
        for n in sorted(set(x[r][2])|set(y[r][2])):
            a=x[r][2].get(n,'缺脚');b=y[r][2].get(n,'缺脚')
            if a!=b:wires.append(f'{r}.{n}  {a or "未接"} → {b or "未接"}')
    return dict(before=old['digest'],after=q['digest'],added=sorted(y.keys()-x.keys()),
        removed=sorted(x.keys()-y.keys()),changed=changed,wires=wires,
        previousQty=old['state']['qty'],qty=q['state']['qty'],
        deltaFen=now['estimate']-last['estimate'] if not (last['missing'] or now['missing']) else None,
        verifiedSavings=None)

def risks(q,b,v,native):
    issues=[]
    def add(level,where,what,fix):
        issues.append(dict(level=level,where=where,what=what,fix=fix))
    if not native:add('待补','嘉立创','没有配套另存工程及网表','在同一工程导出 .enet 和 .epro2，再同时导入。')
    add('待补','ERC / DRC','外部检查未经独立签收','运行原生原理图检查，并保存 PCB 两轮检查和关标签重开证据。')
    for a in b['parts']:
        if 'TBD' in a['value']:add('阻止投板',a['ref'],a['value']+' 具体型号未定','确认型号、封装、引脚顺序并重新核价。')
    add('阻止投板','J1 / SH','USB-C 候选槽孔方向和板厚待确认','比对最终料号尺寸图、板边位置和四个固定槽。')
    add('复核','U1 / 41','九个同号热焊盘，天线仅做预设禁铜检查','确认钢网、回流路径和实际外壳净空。')
    add('复核','U2 / L1 / FB','开关电源环路未作仿真或实测','检查输入、输出电容回路和反馈线与 LX 的距离。')
    if not q['design']['requirements']['current']:
        add('待补','电源','缺少客户峰值电流','补录负载工况后确认线宽、压降和散热。')
    add('复核','铜层','显式走线，未铺铜','检查阻抗、连续回流和压降，修改后重新验板。')
    for i in v['issues']:add('复核','方案',i['text'],'回到方案与原始需求逐项确认。')
    return issues

def evidence_form(q):
    return dict(planDigest=q['digest'],project='CP_PCB_R1_'+q['digest'][:12].upper(),
                editor='',reviewer='',firstTime='',secondTime='',firstErrors=None,secondErrors=None,
                firstChecks=None,secondChecks=None,airwires=None,schematicErrors=None,
                screenshots=['first.png','closed.png','reopened.png','second.png','nets.png','erc.png'])

def evidence(data,q):
    if not data:return dict(status='MISSING')
    files=unzip(blob(data,10_000_000),12_000_000,7)
    return validate_evidence(files,evidence_form(q))

def validate_evidence(files,form):
    need(set(files)=={'record.json',*form['screenshots']},'补证 ZIP 需要 record.json 和列出的 6 张原图，文件放根目录。')
    record=strict(files['record.json'].decode('utf-8-sig'))
    need(set(record)==set(form) and all(record[k]==form[k] for k in ('planDigest','project','screenshots')),
         '证据模板或工程指纹不符。')
    need(all(type(record[k])==str and 0<len(record[k].strip())<=100 for k in ['editor','reviewer']),'请填写版本及复验人。')
    from datetime import datetime
    try:t1,t2=[datetime.strptime(record[k],'%Y-%m-%d %H:%M:%S') for k in ('firstTime','secondTime')]
    except (ValueError,TypeError):raise InputError('请填写两轮检查时间 YYYY-MM-DD HH:MM:SS。')
    need(t2>t1,'第二轮检查时间须晚于第一轮。')
    counts=['firstErrors','secondErrors','airwires','schematicErrors','firstChecks','secondChecks']
    need(all(type(record[k])==int and 0<=record[k]<=100000 for k in counts) and min(record[k] for k in counts[-2:])>0,
         '检查项、错误数和飞线数必须是实测整数。')
    import struct,zlib
    hashes={}
    for name in form['screenshots']:
        raw=files[name]
        need(raw.startswith(b'\x89PNG\r\n\x1a\n') and raw[12:16]==b'IHDR' and
             raw[-12:]==b'\0\0\0\0IEND\xaeB\x60\x82' and len(raw)>512,'PNG 无效 · '+name)
        width,height=struct.unpack('>II',raw[16:24])
        need(320<=width<=12000 and 180<=height<=12000,'截图尺寸异常 · '+name)
        pos=8;blocks=0;pixels=0
        while pos<len(raw):
            n=int.from_bytes(raw[pos:pos+4],'big');kind=raw[pos+4:pos+8]
            blocks+=1
            need(blocks<=5000 and pos+n+12<=len(raw) and zlib.crc32(raw[pos+4:pos+8+n])==
                 int.from_bytes(raw[pos+8+n:pos+12+n],'big'),'截图校验失败 · '+name)
            if kind==b'IDAT':pixels+=n
            pos+=n+12
        need(pixels>0,'缺少图像数据 · '+name)
        hashes[name]=sha(raw)
    need(len(set(hashes.values()))==6,'存在重复截图，请分别记录每一步。')
    need(not any(record[k] for k in counts[:4]),'实测有错误或飞线。请保留证据、修正工程后重跑。')
    return dict(status='PENDING_HUMAN',record=record,hashes=hashes)

def build(q,generated,v,parts,native,delta,proof):
    b=generated['board'];raw=base64.b64decode(generated['archive'])
    digest=q['digest'];tag=digest[:12].upper()
    need(b['sha256']==sha(raw) and b['digest']==digest and b['unconnected']==0,'工程与当前方案不符。')
    layers,counts=review_gerber.generate(b,parts)
    issues=risks(q,b,v,native)
    if proof['status']=='PENDING_HUMAN':
        for issue in issues:
            if issue['where']=='ERC / DRC':issue.update(what='已登记截图，待人工复验',fix='在原始 ZIP 中核对六张图的工程名、时间与检查结果。')
    pts=[(a['ref'],p) for a in parts for p in a['pins']]
    nc=sum(not p['net'] for _,p in pts)
    qty=q['state']['qty']
    report=dict(schema='costpilot.engineering-review/1',appVersion=VERSION,release=False,approvedForFabrication=False,
        digest=digest,project=PurePosixPath(b['filename']).stem,tier=q['selected'],qty=qty,quoteStatus='INCOMPLETE',
        estimateFen=v['estimate'],batchFen=v['batch'],verifiedSavings=None,
        local=dict(components=len(parts),pins=len(pts),unassigned=nc,pads=len(b['pads']),networks=len(b['nets']),
                   tracks=len(b['tracks']),vias=len(b['vias']),minGap=b['minGap'],unconnected=b['unconnected']),
        native=native or dict(status='MISSING'),evidence=proof,comparison=delta,risks=issues,gerber=counts,
        nativeDRC='NOT_VERIFIED',nativeERC='NOT_VERIFIED')
    files={**layers,'Project/'+b['filename']:raw,'Project/'+tag+'.plan.json':pack(q),
        'Reports/board.json':pack(b),'Reports/engineering.json':pack(report),
        'Evidence/record.json':pack(evidence_form(q))}
    files['Tables/BOM.csv']=csv_file([['位号','标称值','候选封装','每板数量','计划用量','状态','候选状态','候选型号','候选立创编号','资料链接','仅对照型号','仅对照编号','对照链接','待确认事项']]+
        [[a['ref'],a['value'],a['package'],1,qty,'未核准',*catalog.columns(a)] for a in parts])
    files['Tables/Estimate.csv']=csv_file([['方案分组','估价项','每板数量','单价分','每板小计分','依据']]+
        [[a['group'],a['model'],a['units'],a['unitFen'],a['subtotal'],a['basis']] for a in v['lines']])
    files['Tables/Placement.csv']=csv_file([['位号','层','X mm','Y mm','工程旋转角度']]+
        [[a['ref'],'Top',a['x'],round(40-a['y'],5),a['angle']] for a in b['parts']])
    files['Tables/Pins.csv']=csv_file([['位号','脚号','信号','网络','未接原因']]+
        [[ref,p['num'],p['label'],p['net'],p['ncReason']] for ref,p in pts])
    files['Reports/Risks.csv']=csv_file([['级别','位置','发现','建议']]+[list(i.values()) for i in issues])
    checks=report['local']
    files['README.txt']=f"""CostPilot AI · 工程评审包 {tag} · {q['selected']} · {qty} 套
仅供评审，未获制造或发布许可。原生项目位于 Project，可在嘉立创专业版编辑。
设计采用 5 V 输入、左侧 USB-C、{next(a['value'] for a in parts if a['ref']=='U2')}、ESP32-S3-WROOM-1、AHT20 与 OLED 接口。
{len(parts)} 位号，{len(pts)} 个逻辑脚，其中 {nc} 个有未接说明。板框 50 × 40 mm，双层。
{checks['pads']} 焊盘，{checks['tracks']} 段导线，{checks['vias']} 过孔。局部几何复算未连 0。
本地检查仅覆盖已映射电路、引脚关系及基本几何。原生工程与网表比对 {report['native']['status']}。
独立截图材料 {proof['status']}。截图与另存原件另行保管，报告只登记摘要，不能自动证明原生 ERC / DRC 通过。
BOM 按板上位号列示，Estimate 是整组物料的估算，含外接模块。两表不可相加。报价 INCOMPLETE。
Placement 和 Gerber 以左下角为原点，向上为正，底层按顶视。JSON 预览坐标从左上向下。
Gerber 为评审用铜层、阻焊开窗、顶层位号、板框、金属化孔和槽。开窗单边加 0.04 mm，过孔未开窗，
无铺铜、钢网和完整丝印。位号为独立描画，未验证印刷效果。槽孔、贴片角度与天线空间必须人工核准。
请在专业版复核并重新输出正式制造文件。禁止直接下单。风险逐项见 Reports/Risks.csv。
方案含确认资料和来源，外发前需脱敏。校验清单可发现文件变化，不能证明作者身份。
""".encode('utf-8-sig')
    files['Evidence/README.txt']=('请在独立工程中核对方案指纹。打开原理图及 PCB，原理图检查留 erc.png，PCB 首轮结果留 first.png。'
        '保存，关两标签后留 closed.png，重开后留 reopened.png。第二轮 PCB 检查留 second.png，网络面板留 nets.png。'
        '须显示工程名，DRC 截图含时间和检查项数。record.json 填入实测值，时间 YYYY-MM-DD HH:MM:SS。'
        '只把 record.json 和 6 张 PNG 放到 ZIP 根目录，另上传配套 .enet 和另存工程。'
        '不可用旧板或工作台画面替代原图。登记不等于审核。').encode('utf-8-sig')
    files['SHA256SUMS']=''.join(sha(b)+'  '+k+'\n' for k,b in sorted(files.items())).encode()
    return files,report

def run(body):
    try:
        q=body['saved'];v=select(q);parts,nets,_=bd.bind(q);evaluate(parts,v)
        delta=difference(q,parts,body['previous']) if 'previous' in body else None
        need(('native' in body)==('enet' in body),'另存工程和网表必须成对提供。')
        need('evidence' not in body or 'native' in body,'登记截图还需要对应的 EPRO2 与 ENET。')
        proof=evidence(body.get('evidence'),q)
        out=bd.run({'saved':q})
        native=None
        if 'native' in body:
            native=verify_native(blob(body['native'],1_500_000),blob(body['enet'],1_000_000),
                base64.b64decode(out['archive']),parts,out['board'])
        files,report=build(q,out,v,parts,native,delta,proof)
        raw=zip_files(files)
        name='CP_Review_'+q['digest'][:12].upper()+'_'+sha(raw)[:8]+'.zip'
        if 'verify' in body:
            given=blob(body['verify'],3_000_000)
            received=unzip(given,10_000_000,40)
            need(received=={k.casefold():v for k,v in files.items()} and given==raw,
                 '评审包已变化或输入不同，请核对方案、对比版本和附件后重新生成。')
            return dict(checked=dict(sha256=sha(given),files=len(files),digest=q['digest']))
        return dict(report=report,archive=base64.b64encode(raw).decode(),filename=name,sha256=sha(raw))
    except InputError:raise
    except (ValueError,TypeError,KeyError,IndexError,zipfile.BadZipFile,AttributeError,OverflowError):
        raise InputError('工程或附件格式不符，请检查导出文件和确认方案。') from None
