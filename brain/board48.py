"""Offline, same-terms CNY scenarios on top of a verified S45 receipt.
All amounts are integer 1/10000 CNY. This module never mutates an EDA archive.
"""
import re

import budget45
import connector35
import mixed31 as mixed
from core_tools import check, result
from providers import strict
from supply38 import digest

STAGES = ('A', 'B', 'C')
FEES = ('pcb', 'assembly', 'shipping', 'other')
BASIS = ('date', 'terms', 'taxIncluded', 'currency')
ZERO = dict(release=False, allowPurchase=False, verifiedSavings=None, boardQuote='INCOMPLETE')
ISSUES = {'BINDING', 'MIXED_TERMS', 'QUOTE_FORMAT', 'MATERIALS', 'AMOUNT', 'EVIDENCE',
          'RECEIPT_MISMATCH', 'REPLAY_MISMATCH', 'FIELDS', 'MODE'}


def text_ok(v):
    return type(v) is str and 0 < len(v) <= 80 and v.strip() == v and v.isprintable()


def source(project, proof):
    try:
        record = budget45.verify(project, proof)['report']
    except Exception as exc:
        raise ValueError('RECEIPT_MISMATCH') from exc
    # These lines were recomputed by verify. Reuse the exact BOM at each step.
    versions = {}
    for key, spec, lines in zip(STAGES, ('sourceSpec','targetSpec','finalSpec'), record['prices']):
        rows = [dict(ref=ref, supplier=code, model=line['model']) for code,line in lines.items()
                for ref in line['refs']]
        versions[key] = dict(file=mixed.title(record[spec])+'.epro2', rows=rows, sha256=None)
    check(versions['C']['file'] == project['file'] and
          record['targetSpec']['lanes'] == record['finalSpec']['lanes'], 'BINDING')
    return record, versions


def make_input(record, versions, ticket, demo=False):
    # Test prices are deliberately unrelated to vendor quotes or currency conversion.
    basis = dict(date='2026-01-01' if demo else '', terms='DEMO' if demo else '',
                 taxIncluded=True, currency='CNY')
    vendor = 'DEMO' if demo else ''
    codes = {x['supplier']:x['model'] for v in versions.values() for x in v['rows']}
    prices = {'C5160785':1200,'C98220':300,'C115324':200,'C285099':500,
              'C2286':600,'C22966':200,'C286581':100}
    offers = {}
    for code, model in sorted(codes.items()):
        offers[code] = dict(model=model, stockSnapshot=1000000 if demo else None,
                            moq=1 if demo else None, multiple=1 if demo else None,
                            tiers=[[1,prices.get(code,300)]] if demo else [[None,None]],
                            evidenceSHA256=digest(['DEMO',code]) if demo else '')
    batches = {}
    seen_fees = {}
    for key, item in versions.items():
        fees = dict.fromkeys(FEES)
        if demo:
            price = seen_fees.setdefault(item['file'], {'A':250000,'B':300000,'C':380000}[key])
            fees.update(pcb=300000, assembly=price, shipping=80000, other=0)
        batches[key] = dict(**basis, vendor=vendor, file=item['file'], boards=record['boards'],
                            amounts=fees, evidenceSHA256=digest(['DEMO',key]) if demo else '')
    return dict(schema='CP48.1', mode='DEMO' if demo else 'USER', unitScale=10000,
                receiptTicket=ticket, finalSHA256=record['finalSHA256'], boards=record['boards'],
                materials=dict(**basis,vendor=vendor,offers=offers), batches=batches)


def evaluate(quote, record, versions, ticket):
    demo = quote.get('mode') == 'DEMO'
    check(demo or quote.get('mode') == 'USER', 'MODE')
    template = make_input(record, versions, ticket, demo)
    check(set(quote)==set(template) and all(quote[k]==template[k] and type(quote[k]) is type(template[k])
          for k in template if k not in ('materials','batches')), 'BINDING')
    book, batches = quote['materials'], quote['batches']
    check(type(batches) is dict and set(batches)==set(STAGES) and type(book) is dict
          and set(book)==set(template['materials']), 'QUOTE_FORMAT')
    check(text_ok(book['vendor']) and text_ok(book['terms']) and book['currency']=='CNY'
          and book['taxIncluded'] is True, 'MIXED_TERMS')
    check(demo or (book['vendor']!='DEMO' and book['terms']!='DEMO'), 'MODE')
    try:
        offers, _ = connector35.validate_book(book, [dict(spec=record['finalSpec'])])
    except Exception as exc:
        raise ValueError('MATERIALS') from exc
    check(offers.keys() <= template['materials']['offers'].keys(), 'MATERIALS')
    rows = {}
    seen_fees = {}
    for key, version in versions.items():
        batch = batches[key]
        check(type(batch) is dict and set(batch)==set(template['batches'][key])
              and batch['file']==version['file'] and type(batch['boards']) is int
              and batch['boards']==record['boards'], 'BINDING')
        check(all(batch[k]==book[k] for k in BASIS) and batch['taxIncluded'] is True
              and text_ok(batch['vendor']) and batch['vendor']==batches['A']['vendor'], 'MIXED_TERMS')
        check(type(batch['evidenceSHA256']) is str and re.fullmatch('[0-9a-f]{64}',batch['evidenceSHA256']),
              'EVIDENCE')
        fees = batch['amounts']
        check(type(fees) is dict and set(fees)<=set(FEES), 'AMOUNT')
        check(all(v is None or (type(v) is int and 0<=v<=10**12) for v in fees.values()), 'AMOUNT')
        # A no-op edit or a no-op substitution must not manufacture a cost delta.
        normalized = {k:fees.get(k) for k in FEES}
        check(seen_fees.setdefault(batch['file'],normalized)==normalized,'MIXED_TERMS')
        cost = connector35.priced(version,record['boards'],offers,None)
        missing = dict(cost['missing'])
        missing.update({k:'MISSING_FEE' for k in FEES if fees.get(k) is None})
        components = cost['scenarioBOM']
        total = None if missing else components+sum(fees.values())
        check(total is None or total<=9007199254740991, 'AMOUNT')
        rows[key] = dict(file=version['file'], parts=len(version['rows']), components=components,
                         fees=normalized, total=total, missing=missing, lines=cost['lines'])
    complete = all(row['total'] is not None for row in rows.values())
    delta = None
    if complete:
        a,b,c = (rows[k] for k in STAGES)
        delta = dict(function=b['total']-a['total'], sourcing=c['total']-b['total'],
                     net=c['total']-a['total'], partsOnly=c['components']-b['components'],
                     feeChanges={k:c['fees'][k]-b['fees'][k] for k in FEES})
        check(delta['partsOnly']+sum(delta['feeChanges'].values())==delta['sourcing'], 'AMOUNT')
    return dict(**ZERO, source='DEMO' if demo else 'USER_UNVERIFIED', schema='CP48R.1',
                currency='CNY', unitScale=10000, date=book['date'], terms=book['terms'],
                materialVendor=book['vendor'], serviceVendor=batches['A']['vendor'],
                boards=record['boards'], finalSHA256=record['finalSHA256'], receiptTicket=ticket,
                inputDigest=digest(quote), stages=rows, delta=delta,
                scenario='CALCULATED' if complete else 'INCOMPLETE')


def parse(raw, size):
    check(type(raw) is str and len(raw.encode())<=size,'QUOTE_FORMAT')
    data = strict(raw.removeprefix('\ufeff'))
    check(type(data) is dict,'QUOTE_FORMAT')
    return data


def respond(body):
    from studio import fail
    fields = {'op','archive','action'}
    action = body.get('action')
    try:
        project = mixed.recover(body['archive'])
    except Exception:
        return fail('UNSUPPORTED_IMPORT')
    try:
        if action=='replay':
            check(set(body)==fields|{'raw'},'FIELDS')
            saved = parse(body['raw'],160000)
            check(set(saved)=={'report','quote','proof45','ticket'},'REPLAY_MISMATCH')
            proof = saved['proof45']
        else:
            check(action in ('template','demo','calculate') and
                  set(body)==fields|{'proof45'}|({'raw'} if action=='calculate' else set()),'FIELDS')
            proof = body['proof45']
        record, variants = source(project,proof)
        if action=='template':
            return result('TEMPLATE',template=make_input(record,variants,proof['ticket']))
        if action=='demo':
            q = make_input(record,variants,proof['ticket'],True)
        elif action=='replay':
            q = saved['quote']
        else:
            q = parse(body['raw'],48000)
        report = evaluate(q,record,variants,proof['ticket'])
        packet = dict(proof45=proof,quote=q,report=report,ticket=digest(report))
        if action=='replay':
            check(digest(packet)==digest(saved),'REPLAY_MISMATCH')
        return result('MATCH' if action=='replay' else 'PRICED', packet=packet)
    except Exception as exc:
        return fail(str(exc) if str(exc) in ISSUES else 'QUOTE_FORMAT')
