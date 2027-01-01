"""Offline cross-check of the unchanged 100-board request, both greenhouse
designs and previously registered native originals. Generates no approvals."""
from pathlib import Path
from collections import Counter
import csv, json, sys, hashlib, io
base=Path(__file__).resolve().parent
sys.path[:0]=[str(base),str(base/'CostPilot/brain')]
import procurement as pr, custom_board as cb, planning, pcb_design, part_candidates
if not __debug__:raise SystemExit('Assertions required')

def read(name):return json.loads((base/name).read_bytes())
def table(name):
    with (base/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def data():
    public=read('public_match.json')['items']
    items={i['code']:i for i in public}
    assert len(items)==len(public)==31
    assert {i['code'] for i in public if i['hold']}=={'C503357'}
    db=pr.catalog()
    for k,d in db.items():
        q=items[k]
        assert (q['mpn'],q['url'])==(d['mpn'],d['url'])
        if d['family'] in ('R','C','L'):
            val=d['value']
            if d['family']=='R':
                assert q['fields']['阻值']==val.rstrip('R')+'Ω' and q['pkg']==d['package']
            elif d['family']=='C':
                assert q['fields']['容值']==val+'F' and q['pkg']==d['package']
            else:assert q['fields']['电感值']==val and '4x4mm' in q['pkg']
    design=read('RFQ_RC/input.json')
    assert cb.digest(design)==pr.RC and design['qty']==100
    sz,parts,_=cb.parse(design)
    positions={p['ref']:p for p in cb.place(parts,sz)[0]}
    rows=table('RFQ_RC/parts.csv')
    fees=table('RFQ_RC/fees.csv')
    stock=table('RFQ_RC/stock.csv')
    assert len(rows)==21 and len(fees)==3 and len(stock)==8
    assert {r['档位'] for r in fees}==set(pr.TIERS) and all(r['板数']=='100' for r in fees)
    assert {r['商城编号'] for r in stock}==set().union(*(m.values() for m in pr.BOM.values()))
    for r in stock+rows:
        item=items[r['商城编号']]
        assert not item['hold'] and (item['mpn'],item['url'])==(r['厂家料号'],r['商品链接'])
    files={}
    def save(name,rows):
        stream=io.StringIO(newline='')
        csv.writer(stream).writerows(rows)
        files[name]=stream.getvalue().encode('utf-8-sig')
    qty=[]
    for idx,t in enumerate(pr.TIERS,1):
        lines=[r for r in rows if r['档位']==t]
        assert len(lines)==7 and {r['位号']:r['商城编号'] for r in lines}==pr.BOM[t]
        bom=[['档位','位号','型号','编号','设计封装','每板','100板净用量','方式','商品链接']]
        xy=[['档位','位号','型号','编号','X_mm','Y_down_mm','设计角度','方式']]
        for k in sorted(positions):
            p=positions[k]
            i=items[pr.BOM[t][k]]
            r=next(r for r in lines if r['位号']==k)
            assert p['value']==r['标称'] and p['package']==r['封装']
            label=[t,k,i['mpn'],i['code']]
            tech='插件' if k=='J1' else '贴片'
            bom.append(label+[p['package'],1,100,tech,i['url']])
            xy.append(label+[p['x'],p['y'],p['angle'],tech])
        save('BOM_'+str(idx)+'.csv',bom)
        save('Position_'+str(idx)+'.csv',xy)
        for k,n in sorted(Counter(pr.BOM[t].values()).items()):
            refs=' '.join(sorted(a for a,b in pr.BOM[t].items() if b==k))
            qty.append([t,k,items[k]['mpn'],refs,n*100,items[k]['url']])
    assert len(qty)==18 and sum(r[4] for r in qty)==2100
    save('Breaks.csv',[['独立报价','编号','型号','位号','本档净用量不含备损','链接']]+qty)
    review=[]
    for history in ([],['数量改为 200 套，增加蜂鸣器，切换到低成本方案',dict(sku='AHT20',fen=425)]):
        plan=planning.run(dict(design=read('CostPilot/demos/greenhouse.design.json'),history=history))['plan']
        pp={p['ref']:p for p in pcb_design.bind(plan)[0]}
        nets={k:{(int(i['num']) if i['num'].isdigit() else i['num']):i['net'] for i in p['pins'] if i.get('net')} for k,p in pp.items()}
        assert not set(nets['U1']).intersection({28,29,30})
        assert nets['U3']=={2:'V33',3:'SCL',4:'SDA',5:'GND'}
        assert nets['C6']=={1:'V33',2:'GND'} and pp['C6']['value']=='10u'
        for k,n in [('R1','SDA'),('R2','SCL')]:
            assert nets[k]=={1:'V33',2:n} and pp[k]['value']=='4.7k'
        if not history:
            assert nets['D1']=={1:'VIN',2:'FUSED'} and nets['F1']=={1:'VBUS',2:'FUSED'}
            assert nets['U2']=={1:'GND',2:'VIN',3:'VIN',4:'GND',5:'FB',6:'V33',7:'LX'}
        else:
            assert nets['D3']=={1:'V33',2:'BZ_N'} and nets['Q1']=={1:'GATE',2:'GND',3:'BZ_N'}
            assert nets['U2']=={1:'VIN',2:'GND',3:'LX',4:'VIN',5:'FB'}
        for k,p in pp.items():
            d=part_candidates.suggest(p)
            code=d['code'] or d['referenceCode']
            i=items[code]
            assert not d['approved'] and i['mpn']==(d['mpn'] or d['reference'])
            if d['status']=='CANDIDATE':pr.match(d,db[code])
            if d['status']=='NEEDS_SPEC':assert d['referenceUrl']==i['url'] and not d['code']
            assert i['hold']==(d['status']=='LIFECYCLE_HOLD')
            review.append([plan['digest'],k,d['status'],d['mpn'],d['code'],code,i['mpn'],i['url'],
                           i['pkg'],p['package'],' / '.join(str(n)+'='+v for n,v in nets[k].items()),d['review']])
    assert Counter(r[2] for r in review)==dict(CANDIDATE=45,NEEDS_SPEC=6,LIFECYCLE_HOLD=2)
    assert len({r[4] for r in review if r[2]=='CANDIDATE'})==22
    assert [r[:5] for r in review]==[list(r.values())[:5] for r in table('Parts/review.csv')]
    save('Panel53.csv',[['方案','位号','状态','候选型号','候选编号','检索编号含参考项','检索型号','来源','商城封装描述','设计封装','实际脚号及网络','待核']] +review)
    return files

def rc_reference(fault=False):
    """Independent AHT20-F supply stress case. Do not reuse AHT20 silicon data."""
    design=read('RFQ_RC/input.json')
    assert cb.digest(design)==pr.RC
    size,parts,_=cb.parse(design)
    board={p['ref']:p for p in cb.place(parts,size)[0]}
    for ref,names in {'J1':'V33 GND SCL SDA','C1':'V33 GND','C2':'VDD_F GND',
                      'R1':'VDD_F SDA','R2':'VDD_F SCL','R3':'V33 VDD_F',
                      'U1':'NC VDD_F SCL SDA GND NC'}.items():
        assert board[ref]['map']=={str(i):('' if n=='NC' else n) for i,n in enumerate(names.split(),1)}
    assert board['U1']['value']=='AHT20-F'
    assert all(board[n]['value']=='RS-03K4701FT' for n in ['R1','R2'])
    v={n:cb.bench.number(n,board[n]['value']) for n in ['C1','C2','R3']}
    if fault:v['R3']=1200
    deck=f"""RC nominal filtered supply, 980uA load, two low bus lines, 25 C
.temp 25
Vsrc v33 0 3.3
C1 v33 0 {v['C1']}
R3 v33 vf {v['R3']}
C2 vf 0 {v['C2']}
R1 vf sda 4700
R2 vf scl 4700
Iu vf 0 980u
Vctl gate 0 pulse(0 3.3 10m 1u 1u 30m 90m)
Sda sda 0 gate 0 od
Scl scl 0 gate 0 od
.model od SW(Ron=30 Roff=1G Vt=1.6 Vh=.1)
.meas tran released_v avg v(vf) from=5m to=9m
.meas tran held_v min v(vf) from=30m to=39m
.meas tran recover_v avg v(vf) from=69m to=70m
.meas tran supply_a avg i(vsrc) from=35m to=39m
.tran 5u 70m
.end
"""
    limits={'released_v':[2.94,2.96],'held_v':[2.2,2.6],
            'recover_v':[2.94,2.96],'supply_a':[-.0022,-.002]}
    report=dict(scope='AHT20_F_RC_RAIL_ONLY',release=False,siliconVerified=False,
                circuit=deck,limits=limits,electricalPass=False)
    return cb.bench.measure(report,deck,limits,True)

def check():
    files=data()
    for k,v in files.items():assert (base/'Precheck'/k).read_bytes()==v,k
    a=read('Native_evidence.json')
    b=read('Evidence/JointRun.json')['boards']
    assert len({v for k,v in a['files'].items() if k.endswith('.png')})==6
    for d in [a['record'],*b.values()]:
        p=base/('Cases/'+d['board'] if 'board' in d else 'Mixed/'+d['project']+'.epro2')
        assert hashlib.sha256(p.read_bytes()).hexdigest()==d['sourceSHA256']
    gaps=table('Precheck/Quote47.csv')
    assert Counter(r['表单'] for r in gaps)=={'stock.csv':8,'parts.csv':21,'fees.csv':18}
    assert sum(not r['位号或字段'] for r in gaps if r['表单']=='fees.csv')==3
    import native_receipt
    try:native_receipt.verify({'project':'Eight','release':False},{})
    except ValueError:pass
    else:raise AssertionError('missing receipt accepted')
    good,bad=rc_reference(),rc_reference(True)
    assert good['status']=='PARTIAL' and good['referencePass'] and not good['electricalPass']
    assert bad['status']=='BLOCKED' and 'held_v' in bad['failed']
    print('RC AHT20-F power only',good['values'],'wrong R3 blocked')
    print('MATCH 3 RFQs / 21 placements / 8 SKUs, 53 review lines, 3 native source digests')
    print('No original quotes or signatures inferred. verifiedSavings=null release=false')
if __name__=='__main__':check()
