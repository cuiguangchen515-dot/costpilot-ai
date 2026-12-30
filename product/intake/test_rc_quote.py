"""Private, temporary synthetic quote regression for the RC BOM. No user sign-off."""
from pathlib import Path
import csv,io,base64,json,tempfile,sys,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
import quote_desk as desk
from intake_files import need

def check(f):
    def save(table,rows):
        with (f/(table+'.csv')).open('w',encoding='utf-8-sig',newline='') as out:
            w=csv.writer(out);w.writerow(desk.COLUMNS[table].split());w.writerows(rows)
    def expect(condition):
        try:raw,r=desk.assemble(f)
        except ValueError:
            if condition=='BLOCKED':return
            raise
        need(r['status']==condition and r['verifiedSavings'] is None and not r['release'],condition)
        return raw,r
    expect('INCOMPLETE')
    parts,stock,fees=([list(r) for r in desk.rows(f,n)] for n in ('parts','stock','fees'))
    need(len(parts)==21 and len(stock)==8 and len(fees)==3,'BOM changed')
    day=desk.s.today()
    proof=f/'proof/test.csv'
    proof.write_bytes(b'SYNTHETIC REGRESSION ONLY, NOT AN OFFER\n'*4)
    for r in stock:r[3:]=[day,day,'是','200','1','1','1:0.02|100:0.01','test.csv']
    for i,r in enumerate(fees):r[2:]=[day,day,'是','TEST','TEST','4','10',str(10+i),'0','0',str(27+i),'test.csv',f'TEST-{i}']
    save('fees',fees);save('stock',stock)
    expect('INCOMPLETE')
    for r in parts:r[-1]='是'
    save('parts',parts)
    raw,r=expect('PENDING_REVIEW')
    need(len(r['byRef'])==7 and [t['totalFen'] for t in r['options']]==[2700,2800,2900],'totals')
    need(sum(x[0] for x in r['reconciliation'].values())==100,'sum')
    for table,rows,idx,col,v,want in [
        ('fees',fees,0,4,'否','INCOMPLETE'),('fees',fees,0,5,'other','INCOMPLETE'),
        ('fees',fees,0,6,'other','INCOMPLETE'),('fees',fees,0,7,'7','INCOMPLETE'),
        ('fees',fees,0,12,'27.01','INCOMPLETE'),('fees',fees,0,13,'absent.pdf','BLOCKED'),
        ('stock',stock,0,3,'2000-01-01','INCOMPLETE'),('stock',stock,0,5,'否','INCOMPLETE'),
        ('stock',stock,0,6,'99','INCOMPLETE'),('stock',stock,0,8,'0','BLOCKED'),
        ('parts',parts,0,7,'否','INCOMPLETE')]:
        prev=rows[idx][col];rows[idx][col]=v;save(table,rows);expect(want)
        rows[idx][col]=prev;save(table,rows)
    save('stock',stock[:-1]);expect('BLOCKED');save('stock',stock)
    codes={r[1]:r[4:7] for r in parts if r[0]==parts[0][0]}
    for a,b in [('R1','R3'),('C1','C2')]:
        x,y=[next(r for r in parts if r[1]==ref) for ref in (a,b)]
        x[4:7],y[4:7]=codes[b],codes[a];save('parts',parts);expect('BLOCKED')
        x[4:7],y[4:7]=codes[a],codes[b];save('parts',parts)
    for row in fees:row[6]='待确认'
    save('fees',fees);expect('INCOMPLETE')
    for row in fees:row[6]='TEST'
    save('fees',fees)
    stock[0][-1]='bad.jpg';save('stock',stock)
    (f/'proof/bad.jpg').write_bytes(proof.read_bytes())
    expect('BLOCKED')
    print('PASS RC: partial, 7 refs, 3 totals, 16 negative checks | synthetic only | release=false')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        f=Path(temp)/'RFQ_RC';f.mkdir();(f/'proof').mkdir()
        for name in ['parts.csv','stock.csv','fees.csv','input.json']:
            shutil.copyfile(desk.HERE/'RFQ_RC'/name,f/name)
        check(f)
