"""Synthetic regression only. No live quote, no evidence leaves the temporary folder."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys,csv,base64,shutil,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import quote_desk as d
def run(f):
    def save(name,rows):
        with (f/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as out:
            w=csv.writer(out);w.writerow(d.COLUMNS[name].split());w.writerows(rows)
    def get(n):return list(map(list,d.rows(f,n)))
    missing=d.assemble(f)[1]['missing']
    assert sum('缺现货阶梯价' in item for item in missing)==6 and sum('待核对兼容性' in item for item in missing)==15
    day=d.s.today()
    stock=get('stock')
    parts=get('parts')
    for row in stock:
        if row[0]=='C3012622':row[2]='https://item.szlcsc.com/3517691.html'
    for row in parts:
        if row[5]=='C3012622':row[6]='https://item.szlcsc.com/3517691.html'
    save('parts',parts)
    for row in stock:row[3:]=[day,day,'是','200','1','1','1:0.02|100:0.01','mock.csv']
    save('stock',stock)
    proof=f/'proof/mock.csv'
    proof.write_bytes(b'SYNTHETIC NOT A QUOTE '*5)
    assert d.assemble(f)[1]['status']=='INCOMPLETE'
    parts=get('parts')
    for row in parts:row[-1]='是'
    save('parts',parts)
    fees=get('fees')
    for i,row in enumerate(fees):
        row[2:]=[day,day,'是','TEST','TEST','4','10',str(10+i),'0','0',str(25+i),'mock.csv','TEST-'+str(i)]
    save('fees',fees)
    raw,q=d.assemble(f)
    assert q['status']=='PENDING_REVIEW' and q['verifiedSavings'] is None and len(q['byRef'])==5
    assert [r['totalFen'] for r in q['options']]==[2500,2600,2700]
    assert sum(r[0] for r in q['reconciliation'].values())==100
    assert [l['buy'] for l in q['options'][0]['lines'] if len(l['refs'])==2]==[200]
    body=dict(confirmed=True,reviewer='SYNTHETIC TEST',reviewHash=q['reviewHash'])
    def confirm(b):
        return d.s.bundle(dict(body,proof=base64.b64encode(b).decode()),d.template(f))['quote']
    assert confirm(raw)['verifiedSavings']==100
    proof.write_bytes(proof.read_bytes()+b'edited')
    try:confirm(d.assemble(f)[0])
    except ValueError:pass
    else:raise AssertionError('stale approval')
    for i,v in [(4,'否'),(5,'other'),(6,'other'),(7,'6'),(12,'26.01')]:
        x=fees[1][i];fees[1][i]=v;save('fees',fees)
        assert d.assemble(f)[1]['status']=='INCOMPLETE'
        fees[1][i]=x
    save('fees',fees)
    for row in stock:row[6]='99'
    save('stock',stock)
    assert d.assemble(f)[1]['status']=='INCOMPLETE'
    save('parts',parts[:-1])
    try:d.assemble(f)
    except ValueError:pass
    else:raise AssertionError('missing part')
    print('PASS synthetic workflow only | empty, partial, 5 positions, 3 totals, allocation, review hash, tax, process, region, delivery, total, stock, missing ref')
if __name__=='__main__':
    if not __debug__:raise SystemExit('no -O')
    with TemporaryDirectory() as temp:
        f=Path(temp)/'RFQ';f.mkdir();(f/'proof').mkdir()
        for name in ['parts.csv','stock.csv','fees.csv','input.json']:
            shutil.copyfile(d.HERE/'RFQ'/name,f/name)
        run(f)
