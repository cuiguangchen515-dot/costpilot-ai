"""CP42 native return -> fixed-function baseline -> optional domestic 10k substitution."""
import mixed31 as m
import optimize39
import origin39
from core_tools import check

COMMANDS = {'保持功能比价': '', '新增第四路两级低通': 'T', '新增第四路一级低通': 'F',
            '新增第四路二分压': 'V', '新增第四路红灯': 'L'}


def rows(p):
    return {r['ref']:r for r in p['rows']}


def diff(a,b):
    return {k:[a.get(k),b.get(k)] for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}


def compare(src,info,text,count,cap,floor):
    check(type(count) is int and 1<=count<=10000,'COUNT54')
    check(type(cap) is int and 0<cap<=10**11,'CAP54')
    check(type(floor) is int and floor in (50,75),'RATING57')
    check(type(text) is str and text in COMMANDS,'EDIT57')
    extra=COMMANDS[text]
    spec=src['spec']
    check(not extra or len(spec['lanes'])==3,'RANGE57')
    check(src['origin']['allMainland'],'BRAND54')
    base=src
    if extra:
        new=dict(spec,lanes=spec['lanes']+extra)
        if extra=='L' and 'limit' not in new:
            new['limit']='C286581'
        base=m.generate(new)
    check(base['origin']['allMainland'],'BRAND54')
    source_pins=m.contract(spec)[0]
    baseline_pins=m.contract(base['spec'])[0]
    added=diff(source_pins,baseline_pins)
    check(all(a is None for a,b in added.values()) and
          all(rows(base).get(k)==v for k,v in rows(src).items()),'DESIGN57')
    book,=optimize39.plan(base,count,[],'strict')['books']
    original=book['baseline']
    before=original if not extra else optimize39.compare(src,[],count,book['book'])['baseline']
    check(book['book']['currency']=='USD' and before['scenarioBOM'] is not None and
          original['scenarioBOM'] is not None,'PRICE54')
    # Compare only the 10k family. Every other order line must remain fixed.
    choices=[]
    for item in book['candidates']:
        s=item['spec']
        if s!=dict(base['spec'],family=s['family']):
            continue
        amount=item['total']['scenarioBOM']
        rating=item['minResistorVoltage']
        reason=('PRICE_OR_STOCK' if amount is None or not item['eligible'] else
                'RATING' if rating<floor else 'OK')
        choices.append(dict(family=s['family'],brand=m.FAMILY[s['family']],rating=rating,
                            supplier=m.PARTS[s['family']][2],amount=amount,reason=reason))
    eligible=[c for c in choices if c['reason']=='OK']
    check(eligible,'NO_OPTION57')
    winner=min(eligible,key=lambda c:(c['amount'],c['family']!=spec['family']))
    target=base if winner['family']==spec['family'] else m.generate(dict(base['spec'],family=winner['family']))
    check(target['origin']['allMainland'] and
          all(target[k]==base[k] for k in ('geometry','diagram','counts','connectors')) and
          m.contract(target['spec'])[0]==baseline_pins,'DESIGN57')
    swaps=diff(rows(base),rows(target))
    check(all(a and b and a['value']==b['value']=='10k' and
              origin39.RATINGS[b['supplier']]>=floor for a,b in swaps.values()),'DESIGN57')
    cost=optimize39.compare(target,[],count,book['book'])['baseline']
    a,b,c=before['scenarioBOM'],original['scenarioBOM'],cost['scenarioBOM']
    check(c==winner['amount'] and (not swaps or c<b or
          origin39.RATINGS[m.PARTS[spec['family']][2]]<floor),'PRICE54')
    decision='OVER_BUDGET' if c>cap else 'READY' if extra or swaps else 'KEEP'
    report=dict(schema='CP57.1',source=info,text=text,boards=count,capUSD=cap,minRating=floor,
                sourcePrice=a,baselinePrice=b,targetPrice=c,headroom=cap-c,
                baselineFile=base['file'],baselineSpec=base['spec'],targetFile=target['file'],
                targetSpec=target['spec'],counts=target['counts'],mainland=target['origin']['mainland'],
                changes=[dict(channel=4,before='新增',after=m.MODE[extra])] if extra else [],
                pins=added,bom=diff(rows(src),rows(target)),swappedRefs=sorted(swaps),choices=choices,
                comparison='NEW_CHANNEL' if extra else 'UNCHANGED',expansionDelta=b-a,
                baselineRating=origin39.RATINGS[m.PARTS[spec['family']][2]],targetRating=winner['rating'],
                baselineEligible=origin39.RATINGS[m.PARTS[spec['family']][2]]>=floor,
                sameFunctionDelta=c-b,samePinMap=True,sameGeometry=True,
                baselineLines=original['lines'],targetLines=cost['lines'],
                unitScale=10000,currency='USD',priceBasis=book['book']['source'],
                priceSHA256=book['book']['bookSHA256'],decision=decision,
                verifiedSavings=None,boardQuote='INCOMPLETE',allowPurchase=False,release=False,
                nativeStatus='NOT_RUN',requiresRepour=True)
    return target,report
