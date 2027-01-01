"""Local RC supplier response intake. Never edit the submitted inputs or grant approval."""
from pathlib import Path
import base64, csv, io, json, re, sys, tempfile
from html import escape
from collections import Counter, defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import quote_desk as desk
import part_review as pr
from intake_files import need

RC='0f34a4c5af611d879f7cdae1b757e902a295a711d11142a0b545abb8069e4599'
COMMON={'U1':'C3012622','R1':'C116693','R2':'C116693','R3':'C136585','C2':'C380331','J1':'C2691448'}
TIERS=desk.s.TIERS
BOM={t:dict(COMMON,C1=code) for t,code in zip(TIERS,['C6119883','C2846678','C20539422'])}
def catalog():
    with (HERE/'sourcing_catalog.csv').open(encoding='utf-8-sig') as stream:
        rows=list(csv.DictReader(stream,strict=True))
    result={}
    for r in rows:
        code=r['code']
        need(None not in r and all(r.values()) and code not in result and re.fullmatch('C[1-9][0-9]+',code)
             and re.fullmatch('[1-9][0-9]+',r['page']),'商品索引字段重复或缺失')
        r['url']='https://item.szlcsc.com/'+r['page']+'.html'
        result[code]=r
    return result

def match(item,entry):
    pkg=item['package'].removeprefix('CP_R1_').removeprefix('GEN_')
    norm={'R_0603':'0603','C_0603':'0603','C_0805':'0805','HDR_254_1X3':'HDR3',
          'HDR_254_1X4':'HDR4','AHT20_3X3_P1':'AHT20'}
    need(item['code']==entry['code'] and item['mpn']==entry['mpn'] and item['url']==entry['url']
         and norm.get(pkg,pkg)==entry['package'] and item['ref'].rstrip('0123456789')==entry['family']
         and item['value'] in [entry['mpn'],*entry['value'].split('|')],item['ref']+' · 商品身份或标称、封装标识与索引不符')

def greenhouse(runtime,folder,db):
    registered=pr.inspect(folder,list(pr.records(runtime)))
    checked={r['part'] for r in registered['registered']}
    rows=[]
    for digest,item in pr.suggestions(runtime):
        label=digest[:12]+'/'+item['ref']
        status=item['status']
        need(status in ('CANDIDATE','LIFECYCLE_HOLD','NEEDS_SPEC'),'未知核准状态')
        entry={}
        if status=='CANDIDATE':
            need(item['code'] in db and item['code']!='C503357','未登记或禁止采购的编号')
            entry=db[item['code']]
            match(item,entry)
        elif status=='LIFECYCLE_HOLD':
            need(item['code']=='C503357','停售索引已变化')
            entry=db['C503357']
        rows.append(dict(id=label,status=status,code=item['code'],mpn=item['mpn'],value=item['value'],
            package=item['package'],url=entry.get('url',''),details=entry.get('details',''),
            source=entry.get('source',''),note=item['review'],registered=label in checked))
    return dict(rows=rows,register=registered,counts=dict(Counter(r['status'] for r in rows)))

def localfile(folder,name):
    p=folder/name
    need(p.is_file() and not p.is_symlink() and p.resolve().parent==folder.resolve()
         and p.stat().st_size<=500000,'文件缺失、过大或路径异常 '+name)
    return p

def merge(folder,inbox,staged,db):
    # A supplier may supply only some SKUs or tiers. An empty template row is not an update.
    need(desk.template(folder)['digest']==RC,'只允许 38×25 mm 的七位号 RC 候选输入')
    (staged/'input.json').write_bytes(localfile(folder,'input.json').read_bytes())
    entries={}
    for t,ref,val,pkg,mpn,code,url,fit in desk.rows(folder,'parts'):
        need(t in BOM and BOM[t].get(ref)==code and code in db and (t,ref) not in entries,
             '档位、位号或料号与锁定 RC 方案不符 '+ref)
        match(dict(code=code,mpn=mpn,url=url,ref=ref,value=val,package=pkg),db[code])
        entries[t,ref]=desk.yes(fit)
    need(len(entries)==21,'RC 缺位号')
    (staged/'parts.csv').write_bytes(localfile(folder,'parts.csv').read_bytes())
    need(not inbox.is_symlink() and inbox.resolve().parent==inbox.parent.resolve(),'回件目录异常')
    batches=[inbox]
    if inbox.exists():
        for path in sorted(inbox.iterdir()):
            if path.name=='proof' or not path.is_dir():continue
            need(not path.is_symlink() and path.resolve().parent==inbox.resolve() and len(batches)<21,
                 '仅支持最多 20 个分批回件目录，禁止链接目录')
            need(any((path/k).is_file() for k in ('stock.csv','fees.csv')),'批次目录缺少回件表 '+path.name)
            batches.append(path)
    for batch in batches:
        need(not (batch/'parts.csv').exists() and not (batch/'input.json').exists(),'供应商回件不得修改板型或兼容性')
    changes=[]
    for kind,locked in [('stock',3),('fees',2)]:
        name=kind+'.csv'
        original=list(desk.rows(folder,kind))
        data={r[0]:r for r in original}
        expected={code for spec in BOM.values() for code in spec.values()} if kind=='stock' else set(TIERS)
        need(len(data)==len(original) and set(data)==expected,name+' 基线缺失或重复')
        seen=set()
        for batch in batches:
            if not (batch/name).exists():continue
            localfile(batch,name)
            local=set()
            for row in desk.rows(batch,kind):
                key=row[0]
                need(key in data and key not in local and row[:locked]==data[key][:locked],name+' 回件编号、型号、链接或数量不符或重复')
                local.add(key)
                if not any(row[locked:]):continue
                need(key not in seen,name+' 回件批次重复 '+key)
                seen.add(key)
                need(not any(data[key][locked:]) or row==data[key],name+' 与原有记录冲突 '+key)
                need(all(row[locked:]),name+' 请填完本行或整行留空 '+key)
                if kind=='stock':need(len(row)==12,'供应商回件必须注明备损件数，确认无备损填 0')
                data[key]=row
                changes.append(key)
        head=desk.COLUMNS[kind].split()
        if kind=='stock' and any(len(r)==12 for r in data.values()):head.append('备损件数')
        with (staged/name).open('x',encoding='utf-8-sig',newline='') as stream:
            writer=csv.writer(stream)
            writer.writerow(head)
            for row in data.values():
                if len(row)<len(head):
                    need(not any(row[locked:]),'已有现货价需明确备损数后再合并')
                    row=(*row,'')
                writer.writerow(row)
    files=set()
    for kind,col in [('stock',10),('fees',13)]:
        for row in desk.rows(staged,kind):
            if row[col]:files.update(row[col].split('|'))
    proof=staged/'proof'
    proof.mkdir()
    remaining=20000000
    for filename in sorted(files):
        need(re.fullmatch(r'[a-z0-9_-]{1,70}[.](pdf|csv|xlsx|png|jpg|jpeg|json)',filename),'原件文件名异常')
        payload=None
        for home in (folder,*batches):
            parent=home/'proof'
            need(not parent.is_symlink() and parent.resolve()==home.resolve()/'proof','原件目录异常')
            p=parent/filename
            if not p.exists():continue
            need(p.is_file() and not p.is_symlink() and p.resolve().parent==parent.resolve()
                 and p.stat().st_size<=remaining,'原件路径或大小异常')
            raw=p.read_bytes()
            need(payload is None or raw==payload,'两处原件同名但内容不同 '+filename)
            payload=raw
        need(payload is not None,'缺少原件 '+filename)
        remaining-=len(payload)
        (proof/filename).write_bytes(payload)
    return entries,changes

def summarize(staged,entries,changes,db):
    raw,q=desk.assemble(staged)
    need(q['digest']==RC and not q['release'] and q['verifiedSavings'] is None,'询价状态异常')
    rows=[]
    for code in dict.fromkeys(k for spec in BOM.values() for k in spec.values()):
        groups={t:[r for r,k in spec.items() if k==code] for t,spec in BOM.items() if code in spec.values()}
        refs=next(iter(groups.values()))
        need(all(rs==refs for rs in groups.values()),'共用料位号变化')
        entry=db[code]
        messages=[s for s in q['missing'] if s.startswith(code+' · ') or ' · '+code+' ' in s]
        rows.append(dict(code=code,refs=refs,tiers=list(groups),required=len(refs)*q['qty'],
                         reviewed=sum(entries[t,r] for t in groups for r in refs),positions=len(groups)*len(refs),
                         details=entry['details'],mpn=entry['mpn'],url=entry['url'],issues=messages))
    totals=None
    if q['status']=='PENDING_REVIEW':
        totals=[]
        for i,t in enumerate(q['options']):
            values={k:v[i]['fen'] for k,v in q['byRef'].items()}
            common=sum(values[r] for r in COMMON)
            costs=[t['fees'][k] for k in ('pcb','assembly','freight','other')]
            need(common+values['C1']+sum(costs)==t['totalFen'],'档位分解异常')
            totals.append(dict(tier=t['tier'],common=common,c1=values['C1'],fees=costs,total=t['totalFen']))
        need(len({t['common'] for t in totals})==1,'共用料费用不一致')
    return dict(quote=q,items=rows,responses=changes,totals=totals,release=False,
                verifiedSavings=None,approvedForPurchase=False)

def apply_receipt(home,staged,proof,data):
    """A receipt records the operator's decision. Always re-price from the originals."""
    folder=home/'Signed'
    if not folder.exists() and not folder.is_symlink():return
    need(folder.is_dir() and not folder.is_symlink() and folder.resolve()==home.resolve()/'Signed',
         '人工复核目录异常')
    path=folder/'cost-review.json'
    if not path.exists() and not path.is_symlink():return
    raw=localfile(folder,path.name).read_bytes()
    receipt=desk.strict(raw.decode('utf-8-sig'))
    q=data['quote']
    need(q['status']=='PENDING_REVIEW' and not q['missing'] and q['digest']==RC,
         '当前报价不完整或已过期，请将历史回执另存后重新对账')
    need(type(receipt)==dict and receipt.get('status')=='REVIEWED'
         and receipt.get('reviewHash')==q['reviewHash']
         and receipt.get('bookSHA256')==q['bookSHA256']
         and receipt.get('evidence')==q['evidence'] and receipt.get('asOf')==q['asOf'],
         '人工回执与本次报价、原件或日期不一致，请重新复核')
    actual=desk.s.bundle(dict(proof=base64.b64encode(proof).decode(),
        reviewer=receipt.get('reviewer'),confirmed=True,reviewHash=q['reviewHash']),
        desk.template(staged))['quote']
    need(actual['status']=='REVIEWED' and type(actual['verifiedSavings'])==int
         and desk.pack(actual)==desk.pack(receipt),'回执与原件复算结果不符')
    delta=data['totals'][1]['total']-data['totals'][0]['total']
    need(delta==actual['verifiedSavings']==sum(r[0] for r in actual['reconciliation'].values()),
         '均衡与低成本差额未对平')
    data.update(quote=actual,verifiedSavings=delta,
                receiptSHA256=desk.s.de.sha(raw),reviewScope='HUMAN_DECLARATION_ONLY')

def saving_label(fen):
    if fen is None:return '尚未签收'
    v=abs(fen)
    if not v:return '两档同价'
    return ('低成本档节省 ' if fen>0 else '低成本档多花 ')+f'¥{v//100}.{v%100:02d}'

def render(data):
    q=data['quote']
    g=data['greenhouse']
    h=lambda v:escape(str(v))
    def item(r):
        if not r['url']:return '待定'
        return f'<a rel="noreferrer" target="_blank" href="{h(r["url"])}">{h(r["code"])} ↗</a><small>{h(r["mpn"])}</small>'
    def table(header,rows):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+h(c)+'</th>' for c in header.split())+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+c+'</td>' for c in row)+'</tr>' for row in rows)+'</tbody></table></div>'
    def card(title,value):
        return '<div><small>'+h(title)+'</small><b>'+h(value)+'</b></div>'
    body="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>CostPilot · 采购复核</title>
<style>
*{box-sizing:border-box}body{background:#f2f5f5;color:#16304a;font:15px/1.6 "Microsoft YaHei",sans-serif;margin:0}
main{max-width:1160px;padding:28px;margin:auto}header{background:#113047;color:white;border-radius:16px;padding:24px 28px}header small{color:#b8d9da}
nav{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;color:#84e7c7;font-weight:bold}h1{font-size:clamp(23px,4vw,34px);margin:16px 0 0}h2{font-size:21px;margin:24px 0 8px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px;margin:12px 0}.grid div,details,.scroll{border-radius:10px;background:white;border:1px solid #d7e3e5}
.grid div{padding:12px 18px}b{font-size:23px}small{display:block;color:#536877;font-size:13px}
.scroll{overflow:auto;margin:10px 0}table{border-collapse:collapse;width:100%;min-width:750px}th,td{padding:11px 14px;text-align:left;border-bottom:1px solid #e8eeee;vertical-align:top}th{color:#516974;background:#e1eced;white-space:nowrap}
td{font-size:14px;overflow-wrap:anywhere}tr:last-child td{border:0}a,summary{color:#08685d;font-weight:700;cursor:pointer}a{white-space:nowrap}details{padding:12px 16px;margin:12px 0}
.note{background:#fff2d7;color:#783e0b;border-left:4px solid #eba631;padding:12px 18px}p{margin:9px 0}
@media(max-width:640px){main{padding:12px}header{padding:18px}.grid{grid-template-columns:1fr 1fr}}
@media print{main{padding:0}table{min-width:0}td,th{font-size:10px;padding:4px}tr{break-inside:avoid}header,nav,header small{color:#123;background:white}}
</style><main><header><nav><span>CostPilot AI　/　采购复核</span><span>内部评审　·　未发布</span></nav>
<h1>100 块 RC 板，三档报价对照</h1><small>38 × 25 mm　/　双层　/　每档独立核价　/　人民币含税　/　"""+h(q['asOf'])+"""</small></header>"""
    fit=sum(r['reviewed'] for r in data['items'])
    body+='<section class="grid">'+card('报价待处理项',len(q['missing']))+card('已勾选兼容性',f'{fit} / 21')+card('引入凭证文件',len(q['evidence']))+card('整批差额 · 人工复核',saving_label(q['verifiedSavings']))+'</section>'
    body+='<p class="note">'+('当前缺少同条件证据或对账未完成，保留空金额。' if q['missing'] else '三档算术对账完成，请对照原件逐行复核。')+' 报价不构成采购批准。三档共用 6 个位号，仅 C1 料号不同。档位名称不代表可靠性排名。</p>'
    if q['status']=='REVIEWED':
        body+='<p>复核人 '+h(q['reviewer'])+' · 回执与本次原件复算一致，未认证供应商或签署人身份。</p>'
    elif q['status']=='PENDING_REVIEW':
        body+='<p>请在工作台导入 RFQ_RC/input.json，再在现货核价页核对本目录 proof.zip。逐份查看原件后登记本人复核，下载 cost-review.json，放入独立工作副本的 Signed 目录再运行核价。</p>'
    body+='<h2>01　成本构成</h2>'
    titles='方案 共用料 C1 制板 贴装含插件 运费 其他 整批总额'
    if data['totals']:
        def money(fen):return f'¥{fen//100}.{fen%100:02d}'
        body+=table(titles,[[h(t['tier'])]+[money(v) for v in [t['common'],t['c1'],*t['fees'],t['total']]] for t in data['totals']])
        if q.get('chargeBreakdown'):
            body+=table('档位 开机 钢网 贴片 插件 测试 其他杂费',[
                [h(row['tier'])]+[money(row['feesFen'][k]) for k in desk.s.CHARGE_COLUMNS[13:]]
                for row in q['chargeBreakdown']])
        body+='<p>下表为录入金额差异，正数表示比低成本档贵。请核对真实交期、税额和费用归属。</p>'
        def signed(x):return ('−' if x<0 else '')+money(abs(x))
        body+=table('位号或费用 均衡减低成本 高可靠性优先减低成本',
            [[h({'@pcb':'制板','@assembly':'贴装含插件','@freight':'运费','@other':'其他'}.get(k,k)),signed(x),signed(y)] for k,(x,y) in q['reconciliation'].items()])
    else:
        body+=table(titles,[[h(t)]+['—']*7 for t in TIERS])
    body+='<h2>02　八个商城料号</h2><p>每档净用量 700 件。R1、R2 同料合并为 200 件，每档只选一款 C1。净用量未计备损、起订量和整包余量。</p>'
    rows=[]
    for r in sorted(data['items'],key=lambda a:a['refs']):
        scope='三档共用' if len(r['tiers'])==3 else r['tiers'][0]
        rows.append([h(scope),h(' / '.join(r['refs'])),item(r),h(r['details']),str(r['required']),
                     f"{r['reviewed']} / {r['positions']}",h('；'.join(r['issues']) or '待复核原件')])
    body+=table('适用档位 位号 商城与型号 公开参数 净件数 已勾选 报价核对',rows)
    body+='<p>U1 为 AHT20-F。说明书第 6 页图 8 标注 0.8 × 0.5 mm 焊盘、1 mm 脚距和 2 mm 列距。第 8–9 页涉及 RC 滤波、上拉供电和传感器下方布线。复核上拉连接点、上电时序、有效容值及铜皮避让后再签核。</p>'
    if q['missing']:
        body+='<details><summary>逐项查看 '+str(len(q['missing']))+' 个待处理问题</summary><ol>'+''.join('<li>'+h(s)+'</li>' for s in q['missing'])+'</ol></details>'
    body+='<h2>03　温室板器件库</h2>'
    groups=defaultdict(list)
    for row in g['rows']:groups[row['status']].append(row)
    body+='<section class="grid">'+card('候选位号行',len(groups['CANDIDATE']))+card('待确定规格',len(groups['NEEDS_SPEC']))+card('停售冻结',len(groups['LIFECYCLE_HOLD']))+card('手册登记',len(g['register']['registered']))+'</section>'
    for key,title in [('NEEDS_SPEC','规格待定'),('LIFECYCLE_HOLD','停售，禁止自动替换'),('CANDIDATE','候选，按位号展开')]:
        rows=[[h(r['id']),h(r['value'])+'<small>'+h(r['package'])+'</small>',item(r),
               h(r['details'])+'<small>'+h(r['source'])+'</small>',h(r['note']),('已登记' if r['registered'] else '待核')] for r in groups[key]]
        body+=('<details'+(' open' if key!='CANDIDATE' else '')+'><summary>'+title+' · '+str(len(rows))+'</summary>'+table('方案及位号 设计标称 商城与型号 公开参数 人工复核项 手册',rows)+'</details>')
    return body+"""<p class="note">商品信息核对日期为 2026-12-31。商城索引可能滞后，需打开商品页核实。仅比对身份和标称标识，未确认现货、含税阶梯、封装兼容性或原厂认证。未签收，不可直接投板。</p>
<small>报告仅在本地生成。点击商品编号将打开立创商城。重新运行脚本可更新回件记录。</small></main></html>"""

def status_line(result):
    return result['status']+' | open='+str(len(result['missing']))+' | verifiedSavings='+json.dumps(result['verifiedSavings'])+' |'

def run(home,runtime=None):
    db=catalog()
    folder=home/'Parts'
    folder.mkdir(exist_ok=True)
    need(not folder.is_symlink() and folder.resolve()==home.resolve()/'Parts' and not (folder/'review.csv').is_symlink(),'台账路径异常')
    g=greenhouse(runtime or home/'CostPilot',folder,db)
    with tempfile.TemporaryDirectory() as tmp:
        staged=Path(tmp)
        entries,changes=merge(home/'RFQ_RC',home/'Inbox',staged,db)
        data=summarize(staged,entries,changes,db)
        data['greenhouse']=g
        result=desk.report(staged,verbose=False)
        need(result==data['quote'],'复核期间数据变化')
        src=staged/'results'/result['asOf']/result['reviewHash'][:16]
        apply_receipt(home,staged,(src/'proof.zip').read_bytes(),data)
        result=data['quote']
        page=render(data).encode('utf8')
        out=Path(tempfile.mkdtemp(prefix='Review-',dir=home))
        for file in src.iterdir():(out/file.name).write_bytes(file.read_bytes())
        if result['status']=='REVIEWED':
            (out/'report.json').write_bytes(desk.pack(result))
            (out/'missing.txt').write_text('全部金额已复算，保留人工声明。未批准采购。',encoding='utf-8-sig')
        (out/'review.json').write_bytes(desk.pack(data))
        (out/'index.html').write_bytes(page)
        print(status_line(result),out/'index.html','| release=false')
        return out,result['status']

if __name__=='__main__':
    try:
        path,status=run(HERE)
        sys.exit(0 if status in ('PENDING_REVIEW','REVIEWED') else 2)
    except (ValueError,OSError,KeyError,TypeError,csv.Error) as exc:
        print('BLOCKED | quote=INCOMPLETE | verifiedSavings=null | release=false |',exc)
        sys.exit(1)
