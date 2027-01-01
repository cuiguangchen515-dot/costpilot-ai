"""Three procurement choices for a single locked board. Never mix architecture estimates or currencies."""
from datetime import datetime,timezone,timedelta,date
from decimal import Decimal,ROUND_HALF_UP
from collections import defaultdict
import re,base64
from intake_files import need
import delivery as de
from providers import strict

TIERS=['低成本','均衡','高可靠性优先']
PUBLIC={'AHT20':('C503357','515997'),'RS-03K4701FT':('C116693','117947')}
# Validated product-page identities, not electrical or mechanical approval.
CAPS={'0603B104K160NT':('C2846678','3041402'),'TCC0603X7R104K160CT':('C20539422','21878090'),
      'CGA0603X7R104K160JT':('C6119883','7062589')}
FILTER={'RS-03K3600FT':('C136585','147901'),'TCC0805X5R106K100FT':('C380331','352736')}
CATALOG={**PUBLIC,**CAPS,**FILTER,'AHT20-F':('C3012622','3517691'),'PZ254V-11-04P':('C2691448','2801085')}
def today():return datetime.now(timezone(timedelta(hours=8))).date().isoformat()
def nonempty(s):
    return (type(s)==str and s.isprintable() and 0<len(s.strip())<=180 and
            s.strip().casefold() not in {'tbd','unbound','待核实','待定','待签收','待确认','待供应商确认','未知',
                                         'unknown','pending','none','null','n/a','暂无','未确认','-'})
def valid_reviewer(s):
    return nonempty(s) and len(s.strip())<=60 and any(c.isalpha() for c in s)
def money(s,places=2):
    need(type(s)==str and re.fullmatch(r'(?:0|[1-9]\d{0,6})(?:\.\d{1,'+str(places)+r'})?',s),'金额应为非负人民币字符串。')
    return Decimal(s)
def fen(v):return int((v*100).quantize(Decimal(1),rounding=ROUND_HALF_UP))
def units(n):return type(n)==int and 1<=n<=100000000
def link(s):return type(s)==str and re.fullmatch(r'https://item\.szlcsc\.com/[1-9]\d{0,11}\.html',s)

def mpn_ok(mpn,expected):
    if not nonempty(mpn) or mpn.strip()!=mpn:return False
    # Unknown original values (including legitimate model names) need explicit review.
    # Reject bare electrical values and role labels from older exported templates.
    if re.fullmatch(r'[0-9]+(?:[.][0-9]+)?(?:[rkmgunpfµω]+|[rRkK][0-9]{1,3})?',mpn,re.I):return False
    if mpn.upper() in {'HOST','LED','I2C','UART','UART-HDR','INPUT','OUTPUT','GND','NMOS-GSD','LED-KA','PWR','LOGIC','OUT','IN','RESET','BOOT','DC IN','OLED I2C','UART0 3V3 LOGIC','CONTROL'}:return False
    if 'TBD' in mpn.upper() or mpn==expected['package']:return False
    return True

def template(digest,qty,parts,*,legacy=False,r3=False):
    bom=[]
    for a in sorted(parts,key=lambda a:a['ref']):
        mpn=a['value']
        if mpn=='4.7k' and a['package'].endswith('0603') and a['ref'] in ('R1','R2') and 'lands' not in a:
            mpn='RS-03K4701FT'
        cid,url=PUBLIC.get(mpn,('',''))
        if not legacy:
            pkg=a['package']
            valid=(mpn=='AHT20' and pkg in ('GEN_AHT20','CP_R1_AHT20_3X3_P1')) or (
                   mpn=='RS-03K4701FT' and pkg in ('GEN_0603','CP_R1_R_0603') and re.fullmatch('R[0-9]+',a['ref']))
            if not valid:mpn=cid=url=''
        if mpn=='' and a['value']=='AHT20-F' and a['package']=='GEN_AHT20':
            mpn='AHT20-F'
            cid,url=CATALOG[mpn]
            if r3:url=''  # Exact 1.6.0-preview.4 template for archive comparison only.
        bom.append(dict(ref=a['ref'],value=a['value'],package=a['package'],mpn=mpn,code=cid,
                        url='https://item.szlcsc.com/'+url+'.html' if url else '',fitChecked=False))
    return dict(schema='costpilot.stock/1',digest=digest,qty=qty,currency='CNY',offers={},
        options=[dict(tier=t,qty=qty,date='',validTo='',taxIncluded=False,process='',destination='',days=None,
         pcb='',assembly='',freight='',other='',total='',evidence='',quoteId='',
         items=[dict(row) for row in bom]) for t in TIERS])
RC_DIGEST='0f34a4c5af611d879f7cdae1b757e902a295a711d11142a0b545abb8069e4599'
CHARGE_COLUMNS='档位 报价单号 工艺 交付地区 交期天 含税 板材 板厚 铜厚 表面处理 阻焊丝印 贴装面 发票及税率 开机 钢网 贴片 插件 测试 其他杂费'.split()

def charges(opts,proofs):
    """Cross-check the itemized vendor attachment against the three totals."""
    import csv,io
    raw=proofs.get('charges.csv')
    if not raw:return ['贴装明细 · 缺 charges.csv，请随费用原件提供三档分项'],[]
    need(len(raw)<=100000,'贴装明细过大')
    try:
        table=list(csv.reader(io.StringIO(raw.decode('utf-8-sig')),strict=True))
    except (UnicodeError,csv.Error) as exc:
        need(False,'贴装明细文件不是有效 UTF-8 CSV')
    need(len(table)==4 and table[0]==CHARGE_COLUMNS and
         all(len(row)==len(CHARGE_COLUMNS) for row in table),'贴装明细表头或行数不符')
    records={row[0]:row for row in table[1:]}
    need(set(records)==set(TIERS),'贴装明细缺档或档位重复')
    issues=[];sums=[];first=records[TIERS[0]]
    for opt in opts:
        tier=opt['tier'];row=records[tier];prefix=tier+' · 贴装明细 '
        docs=opt['evidence'].lower().split('|')
        if 'charges.csv' not in docs or len(docs)<2:
            issues.append(prefix+'须同时引用 charges.csv 和供应商原件')
        for n,want in enumerate([opt['quoteId'],opt['process'],opt['destination'],str(opt['days']),'是'],1):
            if row[n]!=want:issues.append(prefix+CHARGE_COLUMNS[n]+'与费用单不一致')
        for n in range(6,13):
            if not nonempty(row[n]) or row[n]!=first[n]:
                issues.append(prefix+CHARGE_COLUMNS[n]+'缺失或跨档不一致')
        try:
            values=[fen(money(v)) for v in row[13:]]
        except ValueError:
            issues.append(prefix+'金额未填写或格式错误，确认为零的项目填 0')
            continue
        for field,value,title in [('assembly',sum(values[2:4]),'贴片与插件'),
                                  ('other',sum(values[:2])+sum(values[4:]),'开机、钢网、测试与其他杂费')]:
            diff=value-fen(money(opt[field]))
            if diff:issues.append(prefix+title+f'相差 {diff:+d} 分')
        sums.append(dict(tier=tier,terms=dict(zip(CHARGE_COLUMNS[6:13],row[6:13])),
                         feesFen=dict(zip(CHARGE_COLUMNS[13:],values))))
    return issues,sums

def evaluate(form,book,proofs,reviewer,day=None):
    # All comparisons are computed from the immutable BOM, never from submitted totals.
    now=day or today()
    need(type(book)==dict and set(form)==set(book) and all(book[k]==form[k] for k in
        ('schema','digest','qty','currency')) and units(book['qty']),'报价与板卡、币种或批量不符。')
    offers=book['offers'];opts=book['options'];qty=book['qty']
    need(type(opts)==list and len(opts)==3 and type(offers)==dict and len(offers)<=200,'三档报价结构异常。')
    missing=[];byTier=[];skuMap={};links={};used=set();condition=None
    def require(ok,why):
        if not ok and why not in missing:missing.append(why)
        return bool(ok)
    def evidence(name):
        if type(name)!=str or not name:return False
        names=name.lower().split('|')
        return (len(names)<=12 and len(names)==len(set(names)) and
            all(re.fullmatch('[a-z0-9_-]{1,70}[.](?:pdf|png|jpg|jpeg|json|csv|xlsx)',n)
                and n in proofs for n in names))
    def dates(t):
        try:return t['date']==now and date.fromisoformat(t['validTo'])>=date.fromisoformat(now)
        except (TypeError,ValueError,KeyError):return False
    choices=set()
    for source,opt in zip(form['options'],opts):
        tier=source['tier']
        need(type(opt)==dict and set(opt)==set(source) and opt['tier']==tier and type(opt['qty'])==int and opt['qty']==qty,
             tier+' · 批量或档位与原板不一致。')
        need(type(opt['items'])==list and len(opt['items'])==len(source['items']),tier+' · 物料数量改变。')
        key=(opt['process'],opt['destination'],opt['days'])
        require(all(str(v).strip().lower() not in ('待定','待确认','待供应商确认','未知','unknown','n/a','tbd','暂无','未确认') for v in key[:2]),
                tier+' · 工艺或交付地区尚未确认')
        require(dates(opt) and opt['taxIncluded'] is True and all(nonempty(s) for s in key[:2]) and units(key[2])
             and nonempty(opt['quoteId']) and evidence(opt['evidence']),tier+' · 缺今日含税 PCB、贴装及交期凭证')
        if condition is None:condition=key
        for field,a,b in zip(('工艺','交付地区','交期天数'),key,condition):
            require(a==b,tier+' · '+field+'与低成本档不一致')
        groups=defaultdict(list)
        for expected,row in zip(source['items'],opt['items']):
            ref=expected['ref']
            need(type(row)==dict and row.keys()==expected.keys() and all(row[k]==expected[k] for k in ('ref','package','value')),
                 tier+' · 位号、标称值或封装变化 · '+ref)
            code=row['code']
            sensor=expected['package'] in ('GEN_AHT20','CP_R1_AHT20_3X3_P1')
            model=row['mpn']
            if sensor:
                need(code!='C842826' and row['url']!='https://item.szlcsc.com/902239.html',
                     ref+' · C842826 是 TVS 保护器件，不能作温湿度传感器。')
            if code=='C3012622' or (isinstance(model,str) and model.strip().upper()=='AHT20-F') or (sensor and expected['value']=='AHT20-F'):
                need(sensor and expected['value']=='AHT20-F' and model=='AHT20-F' and code=='C3012622',
                     ref+' · AHT20-F 对应 C3012622，请先用独立候选板核对，禁止套用原板。')
                if not require(link(row['url']),tier+' · '+ref+' 待核实 C3012622 的立创商城国内商品链接'):continue
            if sensor and expected['value']=='AHT20' and nonempty(model):
                need(model=='AHT20',ref+' · 替换传感器请先生成并复核新板。')
            if not require(type(code)==str and re.fullmatch('C[1-9][0-9]{2,10}',code) and link(row['url'])
                    and mpn_ok(row['mpn'],expected),tier+' · '+ref+' 待核定料号、链接和兼容性'):continue
            spec=(row['mpn'],row['package'],row['url'])
            need(skuMap.setdefault(code,spec)==spec and links.setdefault(row['url'],code)==code,code+' · 同料不同封装、型号或链接冲突。')
            if row['mpn']=='AHT20':
                need(row['package'] in ('GEN_AHT20','CP_R1_AHT20_3X3_P1'),ref+' · AHT20 与封装不匹配。')
            # Check the component and the requested value, not just a legitimate URL.
            if model in FILTER or model=='RS-03K4701FT' or model in CAPS:
                category,package,values={
                    'RS-03K3600FT':('R','0603',{'360','360r','360ω'}),
                    'RS-03K4701FT':('R','0603',{'4.7k','4k7','4700','4700r','4700ω'}),
                    'TCC0805X5R106K100FT':('C','0805',{'10u','10uf','10µf','10μf'})
                }.get(model,('C','0603',{'100n','100nf','0.1u','0.1uf','0.1µf','0.1μf'}))
                need(ref.startswith(category) and row['package'].endswith('_'+package)
                     and (row['value']==model or row['value'].lower() in values),
                     ref+' · 商城型号与标称值或封装不一致。')
            if row['mpn']=='RS-03K4701FT':
                need(row['package'] in ('GEN_0603','CP_R1_R_0603') and re.fullmatch('R[0-9]+',ref),ref+' · 电阻封装或位号不匹配。')
            if row['mpn'] in CAPS:
                need(row['package'].endswith('_0603') and re.fullmatch(r'C[0-9]+',ref),ref+' · 电容封装或位号不匹配。')
            if row['mpn']=='PZ254V-11-04P':
                need(row['package']=='GEN_HDR4' and re.fullmatch(r'J[0-9]+',ref),ref+' · 排针封装或位号不匹配。')
            for name,(cid,pid) in CATALOG.items():
                url='https://item.szlcsc.com/'+pid+'.html'
                if name==row['mpn'] or cid==code or url==row['url']:
                    need((name,cid,url)==(row['mpn'],code,row['url']),ref+' · 已知商城映射不符。')
            # Stock quotes may arrive before the fit review. Never cost a partial group.
            used.add(code)
            if code=='C503357':
                require(False,tier+' · '+ref+' C503357 商城页已停售，请复核替代板')
                continue
            require(row['fitChecked'] is True,tier+' · '+ref+' 待核对兼容性')
            groups[code].append(ref)
        lines=[]
        for code,refs in sorted(groups.items()):
            o=offers.get(code)
            if not require(type(o)==dict,code+' · 缺现货阶梯价'):continue
            need(set(o)-{'spares'}==set('mpn url date validTo taxIncluded stock moq multiple tiers evidence'.split()),code+' · 阶梯价字段错误。')
            model,package,url=skuMap[code]
            need(o['mpn']==model and o['url']==url,code+' · 商品来源与选料不符。')
            if not require(dates(o) and o['taxIncluded'] is True and evidence(o['evidence']),code+' · 缺今日含税现货原件'):continue
            moq,mult,stock=o['moq'],o['multiple'],o['stock']
            need(units(moq) and units(mult) and type(stock)==int and 0<=stock<=10**10,code+' · 库存或包装不符。')
            spare=o.get('spares',0)
            need(type(spare)==int and 0<=spare<=100000000,code+' · 备损件数须为非负整数。')
            needed=qty*len(refs)
            buy=((max(needed+spare,moq)+mult-1)//mult)*mult
            need(type(o['tiers'])==list and 1<=len(o['tiers'])<=40,code+' · 缺采购阶梯。')
            prev=0;unit=None
            for item in o['tiers']:
                need(type(item)==list and len(item)==2 and units(item[0]) and item[0]>prev,code+' · 阶梯起点无效。')
                prev=item[0];price=money(item[1],6)
                need(price>0,code+' · 不能使用零元物料。')
                if prev<=buy:unit=price
            need(unit is not None and o['tiers'][0][0]<=moq,code+' · 起订价不完整。')
            require(stock>=buy,tier+' · '+code+f' 现货不足 · 需采购 {buy} 件，现货 {stock} 件')
            cost=fen(unit*buy)
            need(0<cost<=10**12,code+' · 行金额超出范围。')
            if any(r['fitChecked'] is not True for r in opt['items'] if r['code']==code):continue
            lines.append(dict(refs=refs,code=code,mpn=model,url=url,required=needed,spares=spare,
                              extra=buy-needed-spare,buy=buy,stock=stock,
                              unit=str(unit),fen=cost,proof=o['evidence']))
        fees={}
        for k in ('pcb','assembly','freight','other','total'):
            if require(opt[k]!='',tier+' · 未填 '+k):fees[k]=fen(money(opt[k]))
        amount=None
        if len(fees)==5 and sum(len(l['refs']) for l in lines)==len(source['items']):
            require(fees['assembly']>0 and fees['pcb']>0,tier+' · PCB 或贴装缺少有效金额')
            amount=sum(l['fen'] for l in lines)+sum(fees[k] for k in fees if k!='total')
            require(amount==fees['total'],tier+f" · 物料和费用合计 {amount} 分，单据 {fees['total']} 分，相差 {amount-fees['total']:+d} 分，未对平")
        byTier.append(dict(tier=tier,lines=lines,fees=fees,totalFen=amount,
            documents=opt['evidence'],quoteId=opt['quoteId'],date=opt['date'],validTo=opt['validTo'],
            process=opt['process'],destination=opt['destination'],days=opt['days']))
        if not missing:
            # Do not infer a saving by cloning the same quote under another filename.
            # A renamed attachment or different invoice number cannot create a new pricing option.
            choices.add((tuple(r['code'] for r in opt['items']),tuple(sorted(fees.items()))))
    need(set(offers)<=used,'存在未绑定的供应商报价。')
    if not missing:require(len(choices)==3,'三档中存在选料及费用完全相同的副本，请核对方案。')
    breakdown=[]
    if form['digest']==RC_DIGEST and not missing:
        issues,breakdown=charges(opts,proofs)
        missing.extend(issues)
    complete=not missing
    confirmed=complete and valid_reviewer(reviewer)
    delta=None
    if complete:
        # Balance rounding and packaging residues deterministically across references.
        def share(t):
            out={'@'+k:v for k,v in t['fees'].items() if k!='total'}
            for line in t['lines']:
                d,r=divmod(line['fen'],len(line['refs']))
                out.update({ref:d+int(i<r) for i,ref in enumerate(line['refs'])})
            return out
        low,base,high=map(share,byTier)
        delta={r:[base[r]-low[r],high[r]-low[r]] for r in base}
        need(all(sum(row[i] for row in delta.values())==byTier[i+1]['totalFen']-byTier[0]['totalFen'] for i in range(2)),'分摊金额异常。')
    return dict(schema='costpilot.cost-review/1',digest=book['digest'],qty=qty,asOf=now,release=False,
        status='REVIEWED' if confirmed else 'PENDING_REVIEW' if complete else 'INCOMPLETE',
        verifiedSavings=byTier[1]['totalFen']-byTier[0]['totalFen'] if confirmed else None,
        scope='CNY_FEN_BATCH_BALANCED_MINUS_LOW',reconciliation=delta,options=byTier,missing=missing,
        # Explicit per-position source mapping, including packaging and rounding residues.
        byRef={ref:[dict(code=l['code'],mpn=l['mpn'],url=l['url'],proof=l['proof'],
                         fen=share(t)[ref]) for t in byTier for l in t['lines'] if ref in l['refs']]
               for ref in delta if not ref.startswith('@')} if complete else {},
        chargeBreakdown=breakdown,reviewer=reviewer if confirmed else None,evidence={k:de.sha(v) for k,v in proofs.items()},
        bookSHA256=de.sha(de.pack(book)),supplierAuthenticated=False)

def bundle(body,form):
    if 'proof' not in body:return dict(form=form)
    files=de.unzip(de.blob(body['proof'],12000000),20000000,190)
    need('quotes.json' in files,'请将 quotes.json 和原件放在 ZIP 根目录。')
    book=strict(files.pop('quotes.json').decode('utf-8-sig'))
    for name,raw in files.items():
        need(re.fullmatch(r'[a-z0-9_-]{1,70}\.(pdf|png|jpg|jpeg|json|xlsx|csv)',name) and len(raw)>64,'原件为空、路径不符或格式不受支持。')
        if name.endswith(('.jpg','.jpeg')):
            need(raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9'),'JPEG 文件头或结尾异常。')
        if name.endswith('.pdf'):need(raw.startswith(b'%PDF-'),'PDF 文件头异常。')
        if name.endswith('.png'):need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'PNG 文件头异常。')
        if name.endswith('.xlsx'):need(raw.startswith(b'PK\x03\x04'),'表格文件头异常。')
        if name.endswith('.json'):need(type(strict(raw.decode('utf-8-sig'))) in (list,dict),'报价原件 JSON 异常。')
    reviewer=body.get('reviewer','')
    need(type(reviewer)==str and len(reviewer)<=60,'复核人信息异常。')
    if reviewer:need(valid_reviewer(reviewer),'复核人须填写可辨识的姓名或代号。')
    report=evaluate(form,book,files,reviewer.strip())
    if reviewer:
        need(report['status']=='REVIEWED' and body.get('reviewHash')==de.sha(de.blob(body['proof'],12000000)) and body.get('confirmed') is True,
            '请先完成对账，再人工核对同一份原件。')
    report['reviewHash']=de.sha(de.blob(body['proof'],12000000))
    return dict(quote=report)

def run(body):
    import pcb_design as bd
    q=body['saved'];de.select(q)
    parts=bd.bind(q)[0]
    return bundle(body,template(q['digest'],q['state']['qty'],parts))
