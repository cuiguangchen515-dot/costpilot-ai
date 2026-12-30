"""Opt-in authorized read-only capture. No BOM, project, cart, purchase, or signing."""
from pathlib import Path
import csv,sys,re,json,os
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
import lcsc_read as api

def requests(folder):
    totals={}
    with (folder/'parts.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
        api.check(len(rows)==(21 if folder.name=='RFQ_RC' else 15),'询价表位号行数不符。')
        for r in rows:
            code=r['商城编号'].strip()
            api.check(re.fullmatch(r'C[1-9][0-9]{2,10}',code),'请先确认商城编号')
            if r['封装']=='GEN_AHT20':
                api.check((r['标称'],r['厂家料号'],code)==('AHT20-F','AHT20-F','C3012622'),'请使用单独的 AHT20-F 候选询价表，停止查询错误或停售料号。')
            key=(r['档位'],code)
            totals[key]=totals.get(key,0)+100
    return sorted({(k[1],qty) for k,qty in totals.items()})

def batch(folder,params,connect=api.connect):
    api.check(len(params)==3,'参数应为已确认的只读工具名 编号字段 数量字段')
    pairs=requests(folder)
    call,allowed=connect(os.getenv('LCSC_MCP_TOKEN',''))
    target=folder/'proof'
    api.check(target.resolve()==folder.resolve()/'proof','保存路径不符')
    for code,qty in pairs:
        row=api.capture(call,allowed,params[0],params[1],code,params[2],qty)
        name=code.lower()+'_'+str(qty)+'_'+api.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'
        with (target/name).open('x',encoding='utf8') as f:
            json.dump(row,f,ensure_ascii=False,indent=2)
        print('待核实',name)
if __name__=='__main__':
    try:
        data='RFQ_RC' if sys.argv[1:2]==['--rc'] else 'RFQ'
        if data=='RFQ_RC':sys.argv.pop(1)
        if not sys.argv[1:]:
            print('仅预览。未联网。商城编号与各档净数量',requests(here/data))
        else:batch(here/data,sys.argv[1:])
    except (ValueError,KeyError,TypeError,OSError,AttributeError) as e:
        raise SystemExit(str(e) if type(e)==ValueError else '未完成。请核查授权、工具字段和已保存的原件。')
