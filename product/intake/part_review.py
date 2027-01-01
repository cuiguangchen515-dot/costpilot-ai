"""Local manufacturer evidence register. Never promotes part hints to orderable SKUs."""
from pathlib import Path
import csv, hashlib,io,json,re,sys

HEAD='方案指纹,位号,状态,候选型号,候选编号,手册PDF,SHA256,页码,电气复核,封装复核,引脚复核,审核人,日期'.split(',')
def suggestions(runtime):
    sys.path.insert(0,str(runtime.resolve()/'brain'))
    import planning,pcb_design,part_candidates
    for edits in [[],['数量改为 200 套，增加蜂鸣器，切换到低成本方案',dict(sku='AHT20',fen=425)]]:
        saved=json.loads((runtime/'demos/greenhouse.design.json').read_bytes())
        q=planning.run(dict(design=saved,history=edits))['plan']
        for p in pcb_design.bind(q)[0]:
            item=part_candidates.suggest(p)
            yield q['digest'],item

def records(runtime):
    for digest,item in suggestions(runtime):
        yield [digest,item['ref'],item['status'],item['mpn'],item['code']]

def grouped(runtime):
    groups={}
    for digest,item in suggestions(runtime):
        key=tuple(item[k] for k in ('status','code','mpn','url','package','referenceCode','reference','referenceUrl','review'))
        groups.setdefault(key,[]).append(digest[:12]+'/'+item['ref']+' '+item['value'])
    data=io.StringIO()
    writer=csv.writer(data)
    writer.writerow('状态 商城编号 料号 库内商品链接 封装 对照编号 对照型号 对照链接 复核提示 行数 对应方案及位号'.split())
    for key,refs in sorted(groups.items()):
        writer.writerow([*key,len(refs),' | '.join(refs)])
    return data.getvalue().encode('utf-8-sig')

def require(ok,why):
    if not ok:raise ValueError(why)

def inspect(folder,expected):
    from datetime import date
    path=folder/'review.csv'
    if not path.exists():
        with path.open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(HEAD)
            w.writerows(row+['']*8 for row in expected)
    require(path.stat().st_size<300000,'台账过大')
    rows=csv.reader(io.StringIO(path.read_text('utf-8-sig')),strict=True)
    require(next(rows,None)==HEAD,'台账表头不符')
    left={tuple(row) for row in expected}
    checked=[];todo=[]
    for i,r in enumerate(rows,2):
        require(len(r)==len(HEAD) and tuple(r[:5]) in left,f'第 {i} 行重复或候选已变')
        left.remove(tuple(r[:5]))
        tag=r[0][:12]+'/'+r[1]
        if not any(r[5:]):
            todo.append(dict(part=tag,status=r[2]));continue
        require(r[2]=='CANDIDATE',tag+' 停售和规格未定不能登记为已审')
        name,digest,page,electrical,land,pins,person,day=r[5:]
        require(re.fullmatch('[A-Za-z0-9_-]{1,88}[.]pdf',name),tag+' 原件文件名异常')
        src=folder/name
        require(not src.is_symlink() and src.resolve().parent==folder.resolve() and src.is_file()
                and 256<=src.stat().st_size<=25000000,tag+' 缺手册或大小异常')
        data=src.read_bytes()
        require(data.startswith(b'%PDF-') and b'%%EOF' in data[-1024:] and hashlib.sha256(data).hexdigest()==digest,
                tag+' 手册头尾或摘要不符')
        require(re.fullmatch('[1-9][0-9]{0,3}(?:[,/-][1-9][0-9]{0,3})*',page) and
                electrical==land==pins=='已核' and 1<=len(person.strip())<=60
                and person.isprintable() and any(c.isalpha() for c in person)
                and person.strip().casefold() not in {'待定','待签收','未知','unknown','pending','n/a','tbd'}
                and date.fromisoformat(day)<=date.today(),
                tag+' 需页码、三项人工复核、审核人和日期')
        checked.append(dict(part=tag,code=r[4],sha256=digest,page=page,at=day))
    require(not left,'台账缺少位号')
    return dict(status='INCOMPLETE' if todo else 'PENDING_HUMAN',registered=checked,open=todo,
                inputSHA256=hashlib.sha256(path.read_bytes()).hexdigest(),approvedForPurchase=False,release=False)

if __name__=='__main__':
    runtime,folder=map(Path,sys.argv[1:])
    folder.mkdir(parents=True,exist_ok=True)
    report=inspect(folder,list(records(runtime)))
    groups=grouped(runtime)
    index=folder/('index-'+hashlib.sha256(groups).hexdigest()[:12]+'.csv')
    if not index.exists():
        with index.open('xb') as f:f.write(groups)
    else:require(index.read_bytes()==groups,'候选索引被修改')
    result=folder/('review-'+report['inputSHA256'][:12]+'.json')
    text=json.dumps(report,ensure_ascii=False,indent=2)
    if not result.exists():
        with result.open('x',encoding='utf8') as f:f.write(text)
    else: require(result.read_text('utf8')==text,'已有同名记录内容异常')
    print(report['status'],'registered',len(report['registered']),'open',len(report['open']),'release=false')
