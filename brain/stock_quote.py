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
def today():return datetime.now(timezone(timedelta(hours=8))).date().isoformat()
def nonempty(s):return type(s)==str and 0<len(s.strip())<=180 and s.strip() not in ('TBD','UNBOUND','待核实','-')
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

def template(digest,qty,parts,*,legacy=False):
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
        bom.append(dict(ref=a['ref'],value=a['value'],package=a['package'],mpn=mpn,code=cid,
                        url='https://item.szlcsc.com/'+url+'.html' if url else '',fitChecked=False))
    return dict(schema='costpilot.stock/1',digest=digest,qty=qty,currency='CNY',offers={},
        options=[dict(tier=t,qty=qty,date='',validTo='',taxIncluded=False,process='',destination='',days=None,
         pcb='',assembly='',freight='',other='',total='',evidence='',quoteId='',
         items=[dict(row) for row in bom]) for t in TIERS])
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
        return type(name)==str and re.fullmatch('[a-zA-Z0-9_-]{1,70}[.](?:pdf|png|json|csv|xlsx)',name) and name.lower() in proofs
    def dates(t):
        try:return t['date']==now and date.fromisoformat(t['validTo'])>=date.fromisoformat(now)
        except (TypeError,ValueError,KeyError):return False
    for source,opt in zip(form['options'],opts):
        tier=source['tier']
        need(type(opt)==dict and set(opt)==set(source) and opt['tier']==tier and type(opt['qty'])==int and opt['qty']==qty,
             tier+' · 批量或档位与原板不一致。')
        need(type(opt['items'])==list and len(opt['items'])==len(source['items']),tier+' · 物料数量改变。')
        key=(opt['process'],opt['destination'],opt['days'])
        require(dates(opt) and opt['taxIncluded'] is True and all(nonempty(s) for s in key[:2]) and units(key[2])
             and nonempty(opt['quoteId']) and evidence(opt['evidence']),tier+' · 缺今日含税 PCB、贴装及交期凭证')
        if condition is None:condition=key
        require(key==condition,'工艺、交期或交付地区不一致')
        groups=defaultdict(list)
        for expected,row in zip(source['items'],opt['items']):
            ref=expected['ref']
            need(type(row)==dict and row.keys()==expected.keys() and all(row[k]==expected[k] for k in ('ref','package','value')),
                 tier+' · 位号、标称值或封装变化 · '+ref)
            code=row['code']
            if not require(type(code)==str and re.fullmatch('C[1-9][0-9]{2,10}',code) and link(row['url'])
                    and mpn_ok(row['mpn'],expected) and row['fitChecked'] is True,tier+' · '+ref+' 待核定料号、链接和兼容性'):continue
            spec=(row['mpn'],row['package'],row['url'])
            need(skuMap.setdefault(code,spec)==spec and links.setdefault(row['url'],code)==code,code+' · 同料不同封装、型号或链接冲突。')
            if row['mpn']=='AHT20':
                need(row['package'] in ('GEN_AHT20','CP_R1_AHT20_3X3_P1'),ref+' · AHT20 与封装不匹配。')
            if row['mpn']=='RS-03K4701FT':
                need(row['package'] in ('GEN_0603','CP_R1_R_0603') and re.fullmatch('R[0-9]+',ref),ref+' · 电阻封装或位号不匹配。')
            if row['mpn'] in PUBLIC:
                cid,pid=PUBLIC[row['mpn']]
                need(code==cid and row['url']=='https://item.szlcsc.com/'+pid+'.html',ref+' · 已知商城映射不符。')
            groups[code].append(ref)
        lines=[]
        for code,refs in sorted(groups.items()):
            o=offers.get(code);used.add(code)
            if not require(type(o)==dict,code+' · 缺现货阶梯价'):continue
            need(set(o)==set('mpn url date validTo taxIncluded stock moq multiple tiers evidence'.split()),code+' · 阶梯价字段错误。')
            model,package,url=skuMap[code]
            need(o['mpn']==model and o['url']==url,code+' · 商品来源与选料不符。')
            if not require(dates(o) and o['taxIncluded'] is True and evidence(o['evidence']),code+' · 缺今日含税现货原件'):continue
            moq,mult,stock=o['moq'],o['multiple'],o['stock']
            need(units(moq) and units(mult) and type(stock)==int and 0<=stock<=10**10,code+' · 库存或包装不符。')
            needed=qty*len(refs);buy=((max(needed,moq)+mult-1)//mult)*mult
            need(type(o['tiers'])==list and 1<=len(o['tiers'])<=40,code+' · 缺采购阶梯。')
            prev=0;unit=None
            for item in o['tiers']:
                need(type(item)==list and len(item)==2 and units(item[0]) and item[0]>prev,code+' · 阶梯起点无效。')
                prev=item[0];price=money(item[1],6)
                need(price>0,code+' · 不能使用零元物料。')
                if prev<=buy:unit=price
            need(unit is not None and o['tiers'][0][0]<=moq,code+' · 起订价不完整。')
            require(stock>=buy,tier+' · '+code+' 现货不足')
            cost=fen(unit*buy)
            need(0<cost<=10**12,code+' · 行金额超出范围。')
            lines.append(dict(refs=refs,code=code,mpn=model,url=url,required=needed,buy=buy,stock=stock,
                              unit=str(unit),fen=cost,proof=o['evidence']))
        fees={}
        for k in ('pcb','assembly','freight','other','total'):
            if require(opt[k]!='',tier+' · 未填 '+k):fees[k]=fen(money(opt[k]))
        amount=None
        if len(fees)==5 and sum(len(l['refs']) for l in lines)==len(source['items']):
            require(fees['assembly']>0 and fees['pcb']>0,tier+' · PCB 或贴装缺少有效金额')
            amount=sum(l['fen'] for l in lines)+sum(fees[k] for k in fees if k!='total')
            require(amount==fees['total'],tier+' · 物料、制板、贴装、运费及其他费用与整批总价未对平')
        byTier.append(dict(tier=tier,lines=lines,fees=fees,totalFen=amount))
    need(set(offers)<=used,'存在未绑定的供应商报价。')
    complete=not missing
    confirmed=complete and nonempty(reviewer)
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
        reviewer=reviewer if confirmed else None,evidence={k:de.sha(v) for k,v in proofs.items()},
        bookSHA256=de.sha(de.pack(book)),supplierAuthenticated=False)

def bundle(body,form):
    if 'proof' not in body:return dict(form=form)
    files=de.unzip(de.blob(body['proof'],12000000),20000000,190)
    need('quotes.json' in files,'请将 quotes.json 和原件放在 ZIP 根目录。')
    book=strict(files.pop('quotes.json').decode('utf-8-sig'))
    for name,raw in files.items():
        need(re.fullmatch(r'[a-z0-9_-]{1,70}\.(pdf|png|json|xlsx|csv)',name) and len(raw)>64,'原件为空、路径不符或格式不受支持。')
        if name.endswith('.pdf'):need(raw.startswith(b'%PDF-'),'PDF 文件头异常。')
        if name.endswith('.png'):need(raw.startswith(b'\x89PNG\r\n\x1a\n'),'PNG 文件头异常。')
        if name.endswith('.xlsx'):need(raw.startswith(b'PK\x03\x04'),'表格文件头异常。')
        if name.endswith('.json'):need(type(strict(raw.decode('utf-8-sig'))) in (list,dict),'报价原件 JSON 异常。')
    reviewer=body.get('reviewer','')
    need(type(reviewer)==str and len(reviewer)<=60,'复核人信息异常。')
    report=evaluate(form,book,files,reviewer.strip())
    if reviewer:
        need(body.get('reviewHash')==de.sha(de.blob(body['proof'],12000000)) and body.get('confirmed') is True,
            '请先完成对账，再人工核对同一份原件。')
    report['reviewHash']=de.sha(de.blob(body['proof'],12000000))
    return dict(quote=report)

def run(body):
    import pcb_design as bd
    q=body['saved'];de.select(q)
    parts=bd.bind(q)[0]
    return bundle(body,template(q['digest'],q['state']['qty'],parts))
