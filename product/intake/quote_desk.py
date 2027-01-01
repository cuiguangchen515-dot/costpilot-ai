"""Offline form importer for a fixed 100-board acceptance run. Does not sign."""
from pathlib import Path
import base64,csv,io,sys,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'CostPilot/brain'))
import stock_quote as s,custom_board as cb
from intake_files import need
from delivery import pack,zip_files
from providers import strict

COLUMNS={
 'parts':'档位 位号 标称 封装 厂家料号 商城编号 商品链接 兼容已核',
 'stock':'商城编号 厂家料号 商品链接 报价日期 有效至 含税 现货 起订 包装倍数 阶梯 原件',
 'fees':'档位 板数 报价日期 有效至 含税 工艺 交付地区 交期天 板费 贴装含插件 运费 其他 整批总额 原件 报价单号'}
def rows(d,name):
    p=d/(name+'.csv')
    need(p.stat().st_size<=500000,'表格过大')
    reader=csv.reader(io.StringIO(p.read_text('utf-8-sig')),strict=True)
    head=COLUMNS[name].split()
    actual=next(reader,None)
    if name=='stock' and actual==head+['备损件数']:head=actual
    need(actual==head,name+' 表头变化，使用原模板，保存为 UTF-8 CSV')
    for n,row in enumerate(reader,2):
        if not row:continue
        need(len(row)==len(head),f'{name} 第 {n} 行列数错误')
        yield tuple(x.strip() for x in row)
def yes(x):
    need(x in ('','是','否'),'核对及含税栏只能填 是、否 或留空')
    return x=='是'
def num(x):
    need(re.fullmatch('[0-9]{1,11}',x),'数量应为整数')
    return int(x)
def template(folder):
    spec=strict((folder/'input.json').read_text('utf8'))
    form=cb.run(dict(action='stock',spec=spec))['form']
    need(form['digest'] in ('68e2b1b5889e8dff8447509fc740e649c378e9af31dbfaea3f761a31b98e4365','b8c5e58e0f95c0884664b13ad83044328b9834f0ab00faeb18a971b73fb38f72','0f34a4c5af611d879f7cdae1b757e902a295a711d11142a0b545abb8069e4599') and form['qty']==100,'I2C 验收输入已改变')
    return form
def assemble(folder):
    form=template(folder)
    book=strict(pack(form).decode())
    opts={o['tier']:o for o in book['options']}
    items={(t,r['ref']):r for t,o in opts.items() for r in o['items']}
    for t,ref,val,pkg,mpn,code,url,fit in rows(folder,'parts'):
        row=items.pop((t,ref),None)
        need(row and (val,pkg)==(row['value'],row['package']),t+' '+ref+' 重复、未知或原规格变化')
        row.update(mpn=mpn,code=code,url=url,fitChecked=yes(fit))
    need(not items,'parts 缺少位号')
    bound={r['code']:(r['mpn'],r['url']) for o in opts.values() for r in o['items']}
    expected_codes={r['code'] for o in opts.values() for r in o['items'] if r['code']}
    offered=set()
    for code,mpn,url,day,end,tax,stock,moq,mult,steps,proof,*extra in rows(folder,'stock'):
        need(code not in offered,'stock 编号重复 '+code)
        offered.add(code)
        need(bound.get(code)==(mpn,url),code+' 未匹配 parts')
        if not any((day,end,tax,stock,moq,mult,steps,proof,*extra)):continue
        if extra:need(extra[0]!='',code+' 请明确备损件数，已确认无备损时填 0')
        pairs=[]
        for item in steps.split('|'):
            pair=item.split(':')
            need(len(pair)==2,'阶梯格式为 起点:单价，多档之间用 | 连接')
            pairs.append([num(pair[0]),pair[1]])
        book['offers'][code]=dict(mpn=mpn,url=url,date=day,validTo=end,taxIncluded=yes(tax),
            stock=num(stock),moq=num(moq),multiple=num(mult),tiers=pairs,evidence=proof)
        if extra:book['offers'][code]['spares']=num(extra[0])
    need(offered==expected_codes,'stock 与 parts 编号不齐，请核对全部商品')
    for t,qty,day,end,tax,proc,dest,days,pcb,smt,freight,other,total,proof,qid in rows(folder,'fees'):
        need(t in opts and num(qty)==form['qty'],'fees 档位重复或批量不符')
        opts.pop(t).update(date=day,validTo=end,taxIncluded=yes(tax),process=proc,destination=dest,
            days=num(days) if days else None,pcb=pcb,assembly=smt,freight=freight,other=other,total=total,
            evidence=proof,quoteId=qid)
    need(not opts,'fees 缺档')
    files={'quotes.json':pack(book)}
    total=len(files['quotes.json'])
    for name in sorted({name for r in [*book['options'],*book['offers'].values()] if r['evidence'] for name in r['evidence'].split('|')}):
        need(re.fullmatch('[a-z0-9_-]{1,70}[.](pdf|csv|xlsx|png|jpg|jpeg|json)',name) and name!='quotes.json','原件名只用小写英文、数字、下划线、连字符及支持的扩展名')
        d=folder/'proof'
        p=d/name
        need(d.resolve()==folder.resolve()/'proof' and p.resolve().parent==d.resolve() and p.is_file() and not p.is_symlink(),'原件缺失或路径异常 '+name)
        total+=p.stat().st_size
        need(total<=20000000,'原件总量超过 20 MB')
        files[name]=p.read_bytes()
    raw=zip_files(files)
    result=s.bundle(dict(proof=base64.b64encode(raw).decode()),form)['quote']
    need(result['verifiedSavings'] is None and not result['release'],'导入工具不得自动签收')
    return raw,result
def unresolved(q):
    """Describe missing records without inventing amounts or signing a quote."""
    buf=io.StringIO(newline='')
    w=csv.writer(buf)
    w.writerow(['表单','档位或商城编号','位号或字段','缺项','补齐方式'])
    fees=dict(pcb='板费',assembly='贴装含插件',other='其他',freight='运费',total='整批总额')
    def safe(s):
        return "'"+s if s.lstrip().startswith(('=','-','+','@')) else s
    for message in q['missing']:
        target,_,reason=message.partition(' · ')
        field=''
        if re.fullmatch('C[0-9]+',target):
            file,action='stock.csv','核对含税阶梯、现货、起订、倍数和备损，附当日原件'
        elif target=='贴装明细' or reason.startswith('贴装明细'):
            file,action='charges.csv','核对工艺、税率和六项明细，随原件一起引用'
            field='贴装及其他费用'
        elif '现货不足' in reason and re.fullmatch('C[0-9]+',reason.split()[0]):
            file,action='stock.csv','核对实际采购量、备损和包装倍数，再向供应商确认库存'
            field=reason.split()[0]
        elif '兼容性' in reason:
            file,action='parts.csv','人工查手册、封装与脚序，核准后再登记'
            field=reason.split()[0]
        elif target in s.TIERS:
            file,action='fees.csv','三档同工艺、同交期和地区，按含税原件录入'
            field=fees.get(reason.split()[-1] if reason else '','')
            if '未对平' in reason:field='整批总额'
            for token in ('工艺','交付地区','交期天数'):
                if reason.startswith(token+'与'):field=token.removesuffix('数')
        else:
            file,action='待核','人工复核三档及凭证'
        w.writerow([file,safe(target),safe(field),safe(message),action])
    return buf.getvalue().encode('utf-8-sig')

def report(folder,*,verbose=True):
    raw,q=assemble(folder)
    out=folder/'results'/q['asOf']/q['reviewHash'][:16]
    out.mkdir(exist_ok=True,parents=True)
    data={'proof.zip':raw,'report.json':pack(q),'missing.txt':('\n'.join(q['missing']) or '请逐项对照原件再签收').encode('utf-8-sig')}
    if q['missing']:data['open-items.csv']=unresolved(q)
    if q['byRef']:
        audit=io.StringIO(newline='')
        write=csv.writer(audit).writerow
        write(['档位','位号或费用','编号','净需求','备损','包装起订余量','实购','含税单价元','小计分','商品链接','原件','原件SHA256'])
        for t in q['options']:
            def hashes(names):return '|'.join(q['evidence'][n.lower()] for n in names.split('|'))
            for l in t['lines']:
                write([t['tier'],' '.join(l['refs']),l['code'],l['required'],l['spares'],l['extra'],
                       l['buy'],l['unit'],l['fen'],l['url'],l['proof'],hashes(l['proof'])])
            for key,title in [('pcb','制板'),('assembly','贴装含插件'),('freight','运费'),('other','其他'),('total','整批总额（汇总）')]:
                write([t['tier'],title,'','','','','','',t['fees'][key],'',t['documents'],hashes(t['documents'])])
        data['source-lines.csv']=audit.getvalue().encode('utf-8-sig')
        table=[['位号或费用','低成本分','均衡分','高可靠分','均衡减低成本分','高可靠减低成本分','低成本链接','均衡链接','高可靠链接']]
        for r,delta in q['reconciliation'].items():
            if r.startswith('@'):
                costs=[t['fees'][r[1:]] for t in q['options']]
                links=['']*3
            else:
                costs=[t['fen'] for t in q['byRef'][r]]
                links=[t['url'] for t in q['byRef'][r]]
            table.append([r.lstrip('@'),*costs,*delta,*links])
        table.append(['整批合计',*[sum(row[i] for row in table[1:]) for i in range(1,6)],'','',''])
        buf=io.StringIO(newline='')
        csv.writer(buf).writerows(table)
        data['compare.csv']=buf.getvalue().encode('utf-8-sig')
    for name,value in data.items():
        p=out/name
        if p.exists():need(p.read_bytes()==value,'输出已变，请先保留旧结果并换新目录')
        else:
            with p.open('xb') as f:f.write(value)
    if verbose:
        print(q['status'],'| 缺口',len(q['missing']),'| verifiedSavings=null | release=false')
        print(out)
    return q
if __name__=='__main__':
    try:
        need(sys.argv[1:] in ([],['--rc']),'只允许默认原板或 --rc 候选')
        q=report(HERE/('RFQ_RC' if sys.argv[1:] else 'RFQ'))
        sys.exit(0 if q['status']=='PENDING_REVIEW' else 2)
    except (ValueError,KeyError,TypeError,OSError,csv.Error) as e:
        print('BLOCKED',e)
        sys.exit(1)
