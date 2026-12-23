"""Two designs x two sellers. Quote evidence is local and never self-certifies."""
import csv,io,json,sys
from decimal import Decimal
from pathlib import Path
import engineering as eng
import rc_offers as rc
from rc_offers import require

FIELDS=rc.FIELDS+['stock_qty','shipping_CNY','delivery_basis']
DESIGNS=('c3a','c5')

def sources():
    a,b=[eng.core.ROOT/'refs99'/('CP99_'+k.upper()+'_RC.epro2') for k in DESIGNS]
    reports=[rc.inspect(p) for p in (a,b)]
    require([x['sha256'] for x in reports]==[rc.C3A,rc.C5],'ARCHIVE')
    left,right=map(eng.core.docs,(a,b))
    title=eng.one(v['title'] for _,v in eng.items(eng.core.page(right),'META'))
    eng.verify_edit(left,right,'RC','C1',eng.c5_part(),title)
    require(reports[0]['idealHz']==reports[1]['idealHz']==1061.033,'NOT_COMPARABLE')
    return reports

def rows(blob):
    reader=csv.DictReader(io.StringIO(blob.decode('utf-8-sig'),newline=''),strict=True)
    return reader.fieldnames,list(reader)

def encode(data,fields=FIELDS):
    buf=io.StringIO(newline='')
    writer=csv.DictWriter(buf,fieldnames=fields,extrasaction='ignore')
    writer.writeheader()
    writer.writerows(data)
    return buf.getvalue().encode('utf-8-sig')

def template():
    return encode([row for r in sources() for row in rows(rc.template(r))[1]])

def compare(blob=None,day=None,proof=None):
    reports=sources()
    result=dict(status='INCOMPLETE',sameGeometry=True,idealHz=reports[0]['idealHz'],boards=3,
        changed='C1',scope='CNY_TAX_INCLUDED_MATERIALS_AND_SHIPPING_ONLY',nativeUnbound=['J1','J2'],
        realQuote='INCOMPLETE',verifiedSavingsCNY=None,allowPurchase=False,release=False,
        electricalEquivalence='UNVERIFIED',scenarios=[])
    if blob is None:
        return dict(result,reason='NO_SAME_DAY_LEDGER')
    require(len(blob)<=131072,'SIZE')
    headers,data=rows(blob)
    require(headers==FIELDS and len(data)==12 and all(set(r)==set(FIELDS) for r in data),'TABLE')
    if any(not v or not v.strip() for row in data for v in row.values()):
        return dict(result,reason='MISSING_FIELDS')
    require({r['design'] for r in data}==set(DESIGNS),'DESIGNS')
    costs={}
    conditions={}
    destination=set()
    fixed={}
    for report in reports:
        design=report['design']
        subset=[r for r in data if r['design']==design]
        checked=rc.compare(report,encode(subset,rc.FIELDS),day,proof)
        quantities={(r['channel'],r['refs']):r['buy'] for r in checked['lines']}
        for row in subset:
            ch,ref=row['channel'],row['refs']
            require(rc.number(row['stock_qty'])>=quantities[ch,ref],'STOCK')
            ship=rc.money(row['shipping_CNY'])
            basis=row['delivery_basis']
            require(basis.isprintable() and basis.strip()==basis,'DELIVERY')
            destination.add(basis)
            terms=(row['seller'].casefold(),row['quote_date'],row['tax_basis'],ship)
            require(conditions.setdefault(ch,terms)==terms,'TERMS_DRIFT')
            if ref!='C1':
                item=tuple(row[k] for k in ('confirmed_mpn','supplier_code','unit_CNY','price_break_qty',
                          'MOQ','pack_multiple','extra_CNY','mapping_evidence'))
                require(fixed.setdefault((ch,ref),item)==item,'UNCHANGED_BOM_OR_PRICE_DRIFT')
        for ch in 'AB':
            costs[ch,design]=Decimal(checked[ch.lower()+'CNY'])+conditions[ch][-1]
    require(len(destination)==1,'DELIVERY_DRIFT')
    for ch in 'AB':
        a,b=costs[ch,'c3a'],costs[ch,'c5']
        result['scenarios'].append(dict(channel=ch,baselineCNY=str(a),candidateCNY=str(b),
            differenceCNY=format(a-b,'.4f'),shippingIncludedOnce=True))
    return dict(result,status='SCENARIO_ONLY_PENDING_MANUAL_REVIEW',date=day.isoformat())

if __name__=='__main__':
    try:
        if len(sys.argv)==1:
            output=compare()
        else:
            require(len(sys.argv)==3,'USAGE: compare12.py ledger.csv YYYY-MM-DD')
            ledger=Path(sys.argv[1])
            require(ledger.is_file() and not ledger.is_symlink() and ledger.stat().st_size<=131072,'FILE')
            output=compare(ledger.read_bytes(),rc.day(sys.argv[2]),ledger.parent/'proof')
        print(json.dumps(output,ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,KeyError,csv.Error) as exc:
        print('BLOCKED',str(exc)[:120],'release=false')
        sys.exit(2)
