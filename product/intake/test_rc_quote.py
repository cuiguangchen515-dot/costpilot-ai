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
    _,initial=expect('INCOMPLETE')
    gaps=list(csv.reader(io.StringIO(desk.unresolved(initial).decode('utf-8-sig'))))[1:]
    assert len(gaps)==len(initial['missing'])
    assert {r[0] for r in gaps}=={'parts.csv','fees.csv','stock.csv'}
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
    expect('INCOMPLETE')
    with (f/'proof/charges.csv').open('w',encoding='utf8',newline='') as fp:
        writer=csv.writer(fp)
        writer.writerow(desk.s.CHARGE_COLUMNS)
        for i,t in enumerate(desk.s.TIERS):
            writer.writerow([t,f'TEST-{i}','TEST','TEST','4','是']+['FIXTURE']*7+[0,0,9+i,1,0,0])
    for row in fees:row[13]+='|charges.csv'
    save('fees',fees)
    raw,r=expect('PENDING_REVIEW')
    need(len(r['byRef'])==7 and [t['totalFen'] for t in r['options']]==[2700,2800,2900],'totals')
    need(sum(x[0] for x in r['reconciliation'].values())==100,'sum')
    # Split PCB/SMT originals, plus spares once per SKU (two resistors per board).
    def extended(add):
        with (f/'stock.csv').open('w',encoding='utf-8-sig',newline='') as out:
            w=csv.writer(out);w.writerow(desk.COLUMNS['stock'].split()+['备损件数'])
            for row in stock:w.writerow(row+[add if row[0]=='C116693' else '0'])
    resistor=next(row for row in stock if row[0]=='C116693')
    backup=resistor[:]
    saved=[row[:] for row in fees]
    for kind in ('pcb','smt'):
        (f/'proof'/(kind+'.csv')).write_bytes(('SYNTHETIC ONLY '+kind+' ').encode()*8)
    for i,row in enumerate(fees):
        row[13]='pcb.csv|smt.csv|charges.csv'
        row[12]=str(26+i)+'.20'
    save('fees',fees)
    resistor[6:10]=['240','1','40','1:0.01|240:0.005']
    extended('3')
    raw,r=expect('PENDING_REVIEW')
    line=next(l for l in r['options'][0]['lines'] if l['code']=='C116693')
    need([line[k] for k in ['required','spares','extra','buy','fen']]==[200,3,37,240,120],'spares and rounding')
    need(r['options'][0]['documents']=='pcb.csv|smt.csv|charges.csv' and len(r['evidence'])==4,'proof mapping')
    desk.report(f)
    source=next((f/'results').rglob('source-lines.csv')).read_text('utf-8-sig')
    need(source.count('200,3,37,240,0.005,120')==3 and 'pcb.csv|smt.csv' in source,'export')
    for bad in ('-1','1.5',''):
        extended(bad);expect('BLOCKED')
    resistor[6]='239';extended('3');expect('INCOMPLETE')
    resistor[6]='240';extended('3')
    fees[0][13]='pcb.csv|missing.csv';save('fees',fees);expect('BLOCKED')
    fees[0][13]='pcb.csv|pcb.csv';save('fees',fees);expect('INCOMPLETE')
    resistor[:]=backup;save('stock',stock)
    fees[:]=saved;save('fees',fees)
    expect('PENDING_REVIEW')
    print('PASS split documents, combined spares, stock boundary, tier change, trace export, legacy input')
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
