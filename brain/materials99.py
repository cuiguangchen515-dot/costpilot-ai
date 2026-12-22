"""S9.9 workbench: review only the active archive. No catalog suggestions enter the BOM."""
import re
from decimal import Decimal

import engineering as eng
import rc_market
import rc_offers
import rc_sheet

core=eng.core
HARWIN='https://content.harwin.com/asset/78040b49-a9b7-410c-b55a-a933379a0337/DRG-00409-Technical-Drawing-Datasheet-M20-877-pdf.pdf'


def connector(doc,ref):
    part=eng.slot(doc,ref)[0]
    if part['Value']!='Header_1x02_SMD_2.54' or part['Supplier']!='UNBOUND':
        return None
    fp=doc['FOOTPRINT',part['Footprint']]
    pads=[]
    mm=lambda v:round(v*.0254,4)
    for _,p in core.items(fp,'PAD'):
        pad=p['defaultPad']
        if pad['padType']!='RECT' or p['padAngle']!=0 or p['layerId']!=1:
            return None
        pads.append(dict(pin=p['num'],x=mm(p['centerX']),y=mm(p['centerY']),width=mm(pad['width']),
                         height=mm(pad['height']),angle=0,layer=1))
    if len(pads)!=2 or sorted(p['pin'] for p in pads)!=['1','2']:
        return None
    # Harwin M20-877 family drawing, recommended pattern. Axes aligned, no pin-order inference.
    fit=rc_market.dimensions(pads,dict(pitchMm=2.54,padLongMm=2.51,padShortMm=1.00,spanMm=5.82))
    return dict(ref=ref,mpn='M20-8770242',manufacturer='Harwin',drawing=HARWIN,pads=pads,
                fit=fit,binding='UNBOUND',supplierCode=None,mechanicalFit='UNVERIFIED')


def reference(doc):
    if not rc_sheet.active(doc):
        return None
    rc_sheet.audit(doc)
    model=eng.slot(doc,'C1')[0]['Supplier']
    if model not in ('C6261804',eng.C5_CODE):
        return None
    key,digest=('C5',rc_offers.C5) if model==eng.C5_CODE else ('C3A',rc_offers.C3A)
    path=core.ROOT/'refs99'/('CP99_'+key+'_RC.epro2')
    if not path.is_file() or core.bridge.sha(path)!=digest:
        return None
    other=core.docs(path)
    title=eng.one(x for _,x in core.items(core.page(doc),'META'))['title']
    for (kind,_),rows in other.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            for _,item in core.items(rows,'META'):
                item['title']=title
    rc_sheet.stamp(other,title)
    if other!=doc:
        return None
    return dict(case=key,match='MATCH_AFTER_TITLE',referenceSha256=digest,nativeDRCInherited=False)


def inspect(doc,family):
    rows=[]
    for ref,(comp,a) in sorted(core.attrs(core.bridge.pcb_of(doc)).items()):
        field=eng.slot(doc,ref)[0]
        code=field['Supplier']
        known=bool(re.fullmatch(r'C[1-9][0-9]*',code or ''))
        rows.append(dict(ref=ref,nominal=field['Nominal'],model=field['Value'],
                         footprint=field['Origin Footprint'],supplier=code if known else '',
                         binding='DESIGN_ONLY' if known else 'UNBOUND',channel=comp['attrs']['Channel ID']))
    info=dict(rows=rows,unbound=[r['ref'] for r in rows if not r['supplier']],
              reference=None,connectors=[],release=False,allowPurchase=False,verifiedSavingsCNY=None)
    if family=='RC':
        info['reference']=reference(doc)
        info['connectors']=[part for ref in ('J1','J2') if (part:=connector(doc,ref))]
        resistor=next(r for r in rows if r['ref']=='R1')
        source=rc_market.snapshot()
        obs=next(x for x in source['observations'] if x['refs']=='R1')
        if (resistor['model'],resistor['supplier'])==(obs['mpn'],obs['code']):
            info['observation']=dict(date=source['date'],mpn=obs['mpn'],ref='R1',
                minimum=obs['minimum'],multiple=obs['multiple'],stock=obs['stock'],
                tiers=obs['tiers'],tax='UNKNOWN',proof=source['proof']['A_R1.pdf'])
    return info


def evaluate_lot(obs,count):
    """Price the required quantity vs eligible larger packs on the same observed ladder."""
    core.check(type(count)==int and 1<=count<=9999,'QUANTITY')
    pack=obs['multiple']
    up=lambda qty:((max(qty,obs['minimum'])+pack-1)//pack)*pack
    offers=[]
    for qty in sorted({up(count)}|{up(n) for n,_ in obs['tiers'] if n>count}):
        if qty>obs['stock']:continue
        unit=next((price for n,price in reversed(obs['tiers']) if n<=qty),None)
        if unit:
            offers.append((qty,Decimal(unit)*qty))
    if not offers:return None
    best=min(offers,key=lambda pair:(pair[1],pair[0]))
    return dict(required=count,minimumQty=offers[0][0],minimumLotCNY=str(offers[0][1]),
                lowestDisplayQty=best[0],lowestDisplayCNY=str(best[1]),
                potentialDifferenceCNY=str(offers[0][1]-best[1]),
                verifiedSavingsCNY=None,scope='OBSERVED_R1_ONLY')
