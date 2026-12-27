"""Conditional BOM subtotals only. A quote for connectors is never inferred."""
from datetime import date
import hashlib,json,re
from core_tools import check
from mixed31 import PARTS
import header40

# LCSC public listing observations. USD 1/10000 per piece. Snapshot ages differ.
LISTINGS={
 'C98220':('product-detail/C98220.html','3 months',11889400,[(100,36),(1000,28),(5000,24),(10000,21),(50000,19)]),
 'C25804':('product-image/C25804.html','1 day',4429400,[(100,17),(1000,13),(5000,12),(10000,11),(50000,10)]),
 'C2286':('product-image/C2286.html?whichImg=pcb','1 week',7308900,[(100,77),(1000,59),(4000,46),(8000,40),(48000,38),(100000,36)]),
 'C22966':('product-detail/C22966.html','2 months',317500,[(100,21),(1000,16),(5000,14),(10000,12),(50000,11)]),
 'C285099':('product-detail/C285099.html?is_substitute=1&original_product_code=C163173&original_unit_price=0.0045',
             '2 months',95800,[(100,70),(1000,57),(4000,46),(8000,41),(48000,37),(100000,35)])}
MODELS={p[2]:p[1] for p in PARTS.values()}


MODELS[header40.CODE]=header40.MODEL


def catalog():
    return {k:dict(model=MODELS[k],url='https://www.lcsc.com/'+url,lookupDate='2026-12-24',approxCacheAge=age,
                   stockSnapshot=qty,moq=100,multiple=100,tiers=tiers) for k,(url,age,qty,tiers) in LISTINGS.items()}


def book(raw, models=MODELS):
    if raw is None:return catalog()
    check(type(raw)==dict and raw.keys()=={'currency','taxIncluded','date','vendor','terms','offers'}
          and raw['currency']=='CNY' and raw['taxIncluded'] is True and type(raw['date'])==str and
          date.fromisoformat(raw['date']).isoformat()==raw['date'],'QUOTE_HEADER')
    for key in ('vendor','terms'):
        check(type(raw[key])==str and 1<=len(raw[key].strip())<=80,'TERMS')
    out=raw['offers']
    check(type(out)==dict and 0<len(out)<=len(models) and out.keys()<=models.keys(),'QUOTES')
    for code,line in out.items():
        check(type(line)==dict and set(line)=={'model','stockSnapshot','moq','multiple','tiers','evidenceSHA256'}
              and line['model']==models[code] and re.fullmatch('[a-f0-9]{64}',line['evidenceSHA256']),'QUOTE_SKU')
        for k in ('stockSnapshot','moq','multiple'):
            check(type(line[k])==int and (0 if k=='stockSnapshot' else 1)<=line[k]<=100000000,'QUANTITY')
        check(type(line['tiers'])==list and 1<=len(line['tiers'])<=20,'TIERS')
        prev=0
        for v in line['tiers']:
            check(type(v)==list and len(v)==2 and all(type(n)==int and 0<n<=10000000 for n in v)
                  and v[0]>prev,'TIER')
            prev=v[0]
        check(line['tiers'][0][0]==line['moq'],'MOQ')
    return out


def subtotal(project,count,prices,models=MODELS):
    grouped={}
    for row in project['rows']:
        k=row['supplier']
        if k!='UNBOUND':check(models[k]==row['model'],'PART_BINDING')
        grouped.setdefault(k,[]).append(row['ref'])
    lines={}
    for k,refs in sorted(grouped.items()):
        need=len(refs)*count
        entry=lines[k]=dict(refs=sorted(refs),need=need,model=models.get(k),subtotal=None)
        if k not in prices:
            entry['reason']='UNBOUND' if k=='UNBOUND' else 'MISSING_PRICE'
            continue
        p=prices[k]
        step=p['multiple']
        qty=((max(need,p['moq'])+step-1)//step)*step
        threshold,unit=max((t,u) for t,u in p['tiers'] if t<=qty)
        entry.update(orderQty=qty,extra=qty-need,threshold=threshold,unit=unit)
        if qty>p['stockSnapshot']:entry['reason']='STOCK_SHORT'
        else:entry.update(subtotal=qty*unit)
    missing={k:l['reason'] for k,l in lines.items() if 'reason' in l}
    return dict(file=project['file'],sha256=project['sha256'],lines=lines,missing=missing,
                pricedSubtotal=sum(l['subtotal'] or 0 for l in lines.values()) if len(lines)>len(missing) else None,
                fullTotal=None)


def compare(current,before,count,raw=None):
    check(type(count)==int and 1<=count<=10000,'COUNT')
    prices=book(raw)
    if raw is None and any(p and (len(p['spec'])>2 or p['spec']['family'] in ('H','F')) for p in (current,before)):
        from catalog37 import prices as extended_prices
        prices=extended_prices(True,any(p and 'header' in p['spec'] for p in (current,before)))
    a=subtotal(before,count,prices) if before else None
    b=subtotal(current,count,prices)
    same=bool(a and current['spec']['lanes']==before['spec']['lanes'])
    comparable=bool(same and a['missing']==b['missing']=={'UNBOUND':'UNBOUND'} and
                    a['lines']['UNBOUND']['refs']==b['lines']['UNBOUND']['refs'])
    if same and a['missing']==b['missing']=={}:comparable=True
    delta=b['pricedSubtotal']-a['pricedSubtotal'] if comparable else None
    source=raw if raw is not None else prices
    digest=hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(boards=count,previous=a,current=b,source='USER_UNVERIFIED' if raw else 'LCSC_PUBLIC_CACHE',
                currency='CNY' if raw else 'USD',unitScale=10000,bookSHA256=digest,book=source,
                sameCircuit=same,referenceDelta=delta,status='INCOMPLETE',verifiedSavings=None,allowPurchase=False,
                reason='NO_BASELINE' if not a else 'CIRCUIT_CHANGED' if not same else 'PRICE_GAP' if not comparable
                else 'USER_EVIDENCE_UNVERIFIED' if raw else 'MIXED_SNAPSHOT_DATES_TAX_UNKNOWN')
