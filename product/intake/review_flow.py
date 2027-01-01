"""Offline customer rehearsal. No sign-off or production export."""
import sys,json,csv,io,base64,zipfile,re,argparse,hashlib
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here/'CostPilot/brain'),str(here.parents[1]/'brain')]
import custom_board as cb, passive_check
from intake_files import need

def change(spec,text):
    m=re.fullmatch(r'(?:请)?(?:把|将)\s*([RC][1-9][0-9]{0,2})\s*从\s*([0-9.]+[RkMpun]?)\s*(?:改为|改成|换成)\s*([0-9.]+[RkMpun]?)[。]?',text.strip())
    need(m,'明确写出位号、原值和新值，例如把 R3 从 4.7k 改成 360R')
    ref,old,new=m.groups()
    need(old!=new and re.fullmatch(r'(?:[1-9]\d*|0)(?:\.\d+)?'+(r'[RkM]?' if ref[0]=='R' else r'[unp]'),new)
         and Decimal(new.rstrip('RkMpun'))>0,'新值或单位无效')
    cb.parse(spec)
    rows=list(csv.reader(io.StringIO(spec['csv'])))
    sel=[r for r in rows[1:] if r and r[0].strip()==ref]
    need(len(sel)==1 and sel[0][1].strip()==old,'原值与输入不符，禁止过期修改')
    sel[0][1]=new
    stream=io.StringIO()
    csv.writer(stream,lineterminator='\n').writerows(rows)
    revised=dict(spec,csv=stream.getvalue().rstrip('\n'))
    cb.parse(revised)
    return revised

def estimate(board):
    # One dated reference price band per SKU. No extrapolation beyond its upper bound.
    lookup={('J','SENSE','GEN_HDR4'):('C2691448','0.0984',1000),
            ('J','ADC','GEN_HDR4'):('C2691448','0.0984',1000),
            ('R','4.7k','GEN_0603'):('C116693','0.0222',1000),
            ('R','360R','GEN_0603'):('C136585','0.0105',1000),
            ('C','100n','GEN_0603'):('C6119883','0.0288',1000)}
    items={};unknown=[]
    for p in board['parts']:
        key=p['ref'][0],p['value'],p['package']
        if key not in lookup:unknown.append(p['ref']);continue
        code,price,limit=lookup[key]
        item=items.setdefault(code,dict(refs=[],price=price,limit=limit))
        item['refs'].append(p['ref'])
    for code,r in items.items():
        count=r['qty']=len(r['refs'])*board['qty']
        if not 100<=count<r['limit']:unknown+=r['refs'];continue
        r['fen']=int((Decimal(r['price'])*count*100).quantize(Decimal(1),rounding=ROUND_HALF_UP))
        r['url']='https://item.szlcsc.com/'+next(pid for cid,pid in cb.stock.CATALOG.values() if cid==code)+'.html'
    return dict(source='2026-12-30 REFERENCE ONLY',unpriced=unknown,items=items,
                referenceFen=None if unknown else sum(x['fen'] for x in items.values()),verifiedSavings=None)

def replay(spec,text,demo=False):
    after=change(spec,text)
    data={};states=[];prior=None
    for index,(tag,specimen) in enumerate([('before',spec),('after',after)]):
        get=lambda action,**kw:cb.run(dict(action=action,spec=specimen,**kw))
        r=get('build');b=r['board']
        need(b['unconnected']==0 and not b['release'],'布线未完成')
        review=base64.b64decode(r['archive'])
        z=zipfile.ZipFile(io.BytesIO(review))
        need(z.testzip() is None,'包损坏')
        for line in z.read('SHA256SUMS').decode().splitlines():
            h,k=line.split('  ',1)
            need(hashlib.sha256(z.read(k)).hexdigest()==h,'清单不符')
        form=get('stock')['form']
        need(form['digest']==b['digest'] and json.loads(z.read('Tables/quotes.json'))==form,'工程报价绑定不符')
        native=z.read('Project/'+b['filename'])
        # Read back both sheets from the EPRO2, independently of the request JSON.
        doc=cb.de.c.bridge.docs(io.BytesIO(native))
        observed={}
        for (kind,_),records in doc.items():
            if kind not in ('PCB','SCH_PAGE'):continue
            attr={}
            for typ,_,a in records:
                if typ=='ATTR':attr.setdefault(a['parentId'],{})[a['key']]=a['value']
            for a in attr.values():
                if 'Designator' not in a:continue
                values=observed.setdefault(kind,{})
                need(a['Designator'] not in values,'duplicate designator')
                values[a['Designator']]=a['Nominal']
        expected={a['ref']:a['value'] for a in cb.parse(specimen)[1]}
        need(observed=={'PCB':expected,'SCH_PAGE':expected},'原理图或 PCB 参数不符')
        if index:
            need(prior['digest']!=b['digest'],'未刷新指纹')
            try:cb.stock.evaluate(form,prior,{},'')
            except ValueError:pass
            else:raise ValueError('未阻断旧报价')
        prior=form
        state=dict(readback=observed,digest=b['digest'],parts=len(b['parts']),pads=len(b['pads']),unconnected=b['unconnected'],
                   minGap=b['minGap'],vias=len(b['vias']),native='NOT_RUN',reference=estimate(b) if demo else None)
        if demo:
            sim,circuit,log=passive_check.check(b,[.5,4700/5060][index])
            state['simulation']=sim
            data[tag+'/test.cir']=circuit.encode()
            if log:data[tag+'/ngspice.log']=log.encode()
        else:
            sim=r['checks']['simulation']
            state['simulation']={k:sim[k] for k in ('status','referencePass','electricalPass','failed','unmodeled') if k in sim}
            data[tag+'/checks.json']=cb.de.pack(r['checks'])
        states.append(state)
        data[tag+'/input.json']=json.dumps(specimen,ensure_ascii=False,indent=2).encode()
        data[tag+'/'+b['filename']]=z.read('Project/'+b['filename'])
        data[tag+'/review.zip']=review
        data[tag+'/BOM.csv']=z.read('Tables/BOM.csv')
        data[tag+'/quotes.json']=z.read('Tables/quotes.json')
    result=dict(case='INDEPENDENT_REHEARSAL' if demo else 'USER_INPUT',request=text,states=states,
                staleQuoteRejected=True,verifiedSavings=None,release=False)
    if demo:
        result['referenceDeltaFen']=states[1]['reference']['referenceFen']-states[0]['reference']['referenceFen']
        wrong=change(after,'将 R3 从 360R 改为 36k')
        fault=cb.run(dict(action='build',spec=wrong))['board']
        sim,circuit,log=passive_check.check(fault,4700/5060)
        need(not fault['unconnected'] and not sim['electricalPass'] and 'outb' in sim['analyticFailures'],'异常未被拒绝')
        result['negativeTest']=sim
        data['negative-test.cir']=circuit.encode()
        if log:data['negative-test.log']=log.encode()
        need(result['referenceDeltaFen']==-117 and all(not s['simulation']['analyticFailures'] for s in states),'参考值漂移')
    return result,data

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--input',type=Path)
    parser.add_argument('--change')
    parser.add_argument('--require-spice',action='store_true')
    args=parser.parse_args()
    need(bool(args.input)==bool(args.change),'同时提供 --input 和 --change')
    p=args.input or here/'closeout/divider.json'
    result,data=replay(json.loads(p.read_text('utf-8-sig')),args.change or '把 R3 从 4.7k 改成 360R',not args.input)
    data['report.json']=json.dumps(result,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(args.out,'x',zipfile.ZIP_DEFLATED) as z:
        for k,v in data.items():z.writestr(k,v)
    gates=[s['simulation']['electricalPass'] for s in result['states']]
    print('review only',result['case'],'stale quote rejected', 'electrical',gates,'release=false')
    if args.require_spice:
        fault=result.get('negativeTest',{})
        need(all(gates),'仿真未通过或存在未覆盖的器件')
        if not args.input:
            need(fault.get('status')=='BLOCKED' and fault.get('exitCode')==0 and
                 'outb' in fault.get('failed',[]) and len(fault.get('values',{}))==6,'缺少可验证的故障检测')
if __name__=='__main__':main()
