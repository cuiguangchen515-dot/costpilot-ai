"""Read-only RFQ_RC capture. Drafts never set signoff, fees, spares or savings."""
import csv, json, hashlib, os, sys, tempfile, re
from pathlib import Path
from datetime import datetime,date,timezone,timedelta
from decimal import Decimal
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import lcsc_read as api
import collect_prices
check=api.check
CN=timezone(timedelta(hours=8))
def lookup(obj,path):
    for k in path.split('.'):
        obj=obj[int(k)] if isinstance(obj,list) and k.isdigit() else obj[k]
    return obj

def parse(rec,item,qty,today,fields):
    code=item['商城编号']
    check(rec['endpoint']==api.URL and rec['verified'] is False,'来源不符')
    check(sorted(map(str,rec['arguments'].values()))==sorted([code,str(qty)]),'请求数量或料号不符')
    stamp=datetime.fromisoformat(rec['queriedAt'])
    check(stamp.tzinfo and stamp.astimezone(CN).date()==today,'跨日，重新查询')
    response=rec['result']
    check(not response.get('isError'),'商城查询失败')
    obj=lookup(response,fields.get('root','structuredContent'))
    if isinstance(obj,str):obj=json.loads(obj)
    def v(k):return lookup(obj,fields.get(k,k))
    check(v('code')==code and v('mpn')==item['厂家料号'],'料号或型号不符')
    check(v('currency')=='CNY' and v('taxIncluded') is True,'缺人民币明确含税依据')
    check(date.fromisoformat(v('date'))==today<=date.fromisoformat(v('validTo')),'日期或有效期不符')
    stock,moq,multiple=[v(k) for k in ('stock','moq','multiple')]
    check(all(type(n)==int and 0<n<=1000000000 for n in (stock,moq,multiple)),'库存或起订倍数无效')
    buy=(max(moq,qty)+multiple-1)//multiple*multiple
    check(stock>=buy,'库存不足')
    tiers=v('tiers')
    check(isinstance(tiers,list) and 1<=len(tiers)<=40,'缺价格阶梯')
    rows=[];prior=0;unit=None
    for t in tiers:
        start=lookup(t,fields.get('start','start'))
        price=str(lookup(t,fields.get('price','price')))
        check(type(start)==int and prior<start<=10**9 and re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,8})?',price)
              and Decimal(price)>0,'阶梯不合法')
        if start<=buy: unit=Decimal(price)
        prior=start;rows.append(str(start)+':'+price)
    check(unit is not None and lookup(tiers[0],fields.get('start','start'))<=moq,'未覆盖实际数量')
    draft=dict(item)
    draft.update(报价日期=str(today),有效至=v('validTo'),含税='是',现货=stock,起订=moq,包装倍数=multiple,
                 阶梯='|'.join(rows),原件=code+'.json',备损件数='')
    return draft,dict(net=qty,buyBeforeSpares=buy,unitCNY=str(unit),subtotalBeforeSpares=str(unit*buy))

def run(folder,args,connect=api.connect,dest=None):
    pairs=collect_prices.requests(folder)
    with (folder/'stock.csv').open(encoding='utf-8-sig',newline='') as f:
        lines=list(csv.DictReader(f))
    catalog={x['商城编号']:x for x in lines}
    check(len(lines)==len(catalog)==len(pairs)==8 and all(c in catalog for c,q in pairs),'RC 清单变化')
    if not args:
        for c,q in pairs:print(c,q,catalog[c]['厂家料号'],catalog[c]['商品链接'])
        print('OFFLINE PREVIEW | 8 requests | verifiedSavings=null')
        return
    check(len(args) in (3,4),'只读工具名 编号参数 数量参数 [字段映射.json]')
    fields=json.loads(Path(args[3]).read_text('utf-8-sig')) if len(args)==4 else {}
    call,allowed=connect(os.getenv('LCSC_MCP_TOKEN',''))
    out=Path(tempfile.mkdtemp(dir=dest or here.parent,prefix='RC-draft-'))
    (out/'proof').mkdir()
    today=datetime.now(CN).date()
    report=dict(asOf=str(today),status='INCOMPLETE',release=False,verifiedSavings=None,items={})
    with (out/'stock.draft.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys([*lines[0],'备损件数'])));writer.writeheader()
        for c,q in pairs:
            item=catalog[c];row={k:item[k] if k in ('商城编号','厂家料号','商品链接') else '' for k in item}
            entry=report['items'][c]=dict(net=q,status='REVIEW_REQUIRED')
            try:
                rec=api.capture(call,allowed,args[0],args[1],c,args[2],q)
                raw=json.dumps(rec,ensure_ascii=False,indent=2).encode()
                (out/'proof'/(c+'.json')).write_bytes(raw)
                entry['sha256']=hashlib.sha256(raw).hexdigest()
                row,amounts=parse(rec,item,q,today,fields)
                entry.update(amounts,status='DRAFT_ONLY')
            except (KeyError,TypeError,ValueError,IndexError,AttributeError,OSError) as ex:
                entry['reason']=str(ex) if type(ex)==ValueError and not str(ex).isascii() else '请核查授权、结构、字段与含税原件'
            writer.writerow(row)
    (out/'review.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf8')
    print('DRAFT ONLY',out)
    return report
if __name__=='__main__':
    folder=here/'RFQ_RC'
    if not folder.exists():folder=here/'closeout/RFQ_RC'
    try:
        result=run(folder,sys.argv[1:])
        if result and any(r['status']!='DRAFT_ONLY' for r in result['items'].values()):sys.exit(2)
    except (OSError,KeyError,ValueError,TypeError):sys.exit('商城授权、参数或输入不完整。仅在本地设置 LCSC_MCP_TOKEN。')
