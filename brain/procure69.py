"""Read-only sourcing scenarios for genuine CostPilot MCU exports."""
import csv
from datetime import date
import io
import re
from itertools import product

from catalog69 import PARTS, part, public_prices
from core_tools import check, result
from market32 import subtotal
from supply38 import HEADER, csv_book, digest

R = ('C23162', 'C2907034', 'C116693')
C = ('C2846678', 'C6119883')
MODELS = {k: v[0] for k, v in PARTS.items()}
ERRORS = set('FIELDS COUNT CSV_HEADER CSV_WIDTH TAX MIXED_TERMS OFFER_CHANGED INTEGER CSV_EMPTY '
             'DATE TERMS PART_BINDING TIERS EVIDENCE CSV_SIZE SPEC'.split())


def template(codes):
    buf = io.StringIO(newline='')
    out = csv.writer(buf)
    out.writerow(HEADER)
    for k in sorted(codes):
        out.writerow(['', '', '', 'CNY', '', k, MODELS[k], '', '', '', '', '', ''])
    return buf.getvalue()


def quote_book(text, codes):
    if text is None:
        return dict(mode='REFERENCE', vendor='LCSC', currency='USD', date=None,
                    accessed='2026-12-28', taxIncluded=None, terms='MIXED_CACHE',
                    offers={k: v for k, v in public_prices().items() if k in codes})
    check(type(text) is str and 0 < len(text) <= 80000, 'CSV_SIZE')
    book = csv_book(text.removeprefix('\ufeff'))
    try:
        day = date.fromisoformat(book['date'])
    except ValueError:
        raise ValueError('DATE') from None
    check(day.isoformat() == book['date'] and day <= date.today(), 'DATE')
    check(book['currency'] == 'CNY' and all(0 < len(v) <= 120 and v.strip() == v and
          v.isprintable() for v in (book['vendor'], book['terms'])), 'TERMS')
    for k, line in book['offers'].items():
        check(k in codes and line['model'] == MODELS[k], 'PART_BINDING')
        pin = line['evidenceSHA256']
        check(re.fullmatch('[0-9a-f]{64}', pin) and len(set(pin)) > 1, 'EVIDENCE')
        tiers = line['tiers']
        check(0 < line['moq'] <= 10000000 and 0 < line['multiple'] <= 10000000 and
              tiers[0][0] <= line['moq'] and all(0 < t <= 10000000 and 0 < u <= 10000000
              for t, u in tiers) and all(a[0] < b[0] for a, b in zip(tiers, tiers[1:])), 'TIERS')
    book['mode'] = 'DEMO' if book['vendor'] == 'DEMO' else 'SUBMITTED'
    return book


def compatible(a, b):
    return all(a[k] == b[k] for k in ('kind', 'package', 'spec')) and bool(a['spec'])


def report(p, count, text):
    rows = p['rows']
    codes = {v['supplier'] for v in rows} | set(R + C)
    parts = {k: part(k) for k in sorted(codes)}
    for row in rows:
        check(MODELS[row['supplier']] == row['model'], 'PART_BINDING')
    for group, refs in [(R, ['R1', 'R2']), (C, ['C1'])]:
        check(sorted(v['ref'] for v in rows if v['supplier'] == group[0]) == refs, 'PART_BINDING')
        check(all(compatible(parts[group[0]], parts[k]) for k in group[1:]), 'SPEC')
    book = quote_book(text, codes)
    options = []
    for r, c in product(R, C):
        change = {a: b for a, b in ((R[0], r), (C[0], c)) if a != b}
        bom = []
        for row in rows:
            orig = row['supplier']
            k = change.get(orig, orig)
            bom.append(dict(row, supplier=k, model=MODELS[k], original=orig))
        q = subtotal(dict(file=p['file'], sha256=p['sha256'], rows=bom),
                     count, book['offers'], MODELS)
        total = None if q['missing'] else q['pricedSubtotal']
        baseline = options[0]['amount'] if options else total
        delta = None if total is None or baseline is None else total - baseline
        mainland = sum(parts[v['supplier']]['region'] == 'MAINLAND' for v in bom)
        options.append(dict(id=r+'_'+c, changes=change, mainland=mainland, rows=bom,
                            amount=total, delta=delta, lines=q['lines'], missing=q['missing'],
                            review='PART_REVIEW_REQUIRED' if change else 'ORIGINAL'))
    priced = [o for o in options if o['amount'] is not None]
    def best(pool):
        return min(pool, key=lambda o: (o['amount'], len(o['changes'])))['id'] if pool else None
    return dict(schema='CP69.1', file=p['file'], sha256=p['sha256'], boards=count,
                count=len(rows), parts=parts, book=book, bookSHA256=digest(book), options=options,
                lowest=best(priced), mainlandLowest=best([o for o in priced if o['mainland'] == len(rows)]),
                verifiedSavings=None, boardQuote='INCOMPLETE', evidenceVerified=False,
                allowPurchase=False, release=False)


def respond(body):
    from studio import fail
    import layout66
    import mcu63
    try:
        check(set(body) == {'op','family','boards','archive','csv'} and
              body['family'] in ('CP63','CP66'), 'FIELDS')
        count = body['boards']
        check(type(count) is int and 1 <= count <= 10000, 'COUNT')
        module = layout66 if body['family'] == 'CP66' else mcu63
        p = module.recover(body['archive'], count)
        data = report(p, count, body['csv'])
        return result('QUOTED', report=data, template=template(data['parts']))
    except (csv.Error, StopIteration):
        return fail('CSV_FORMAT')
    except Exception as exc:
        return fail(str(exc) if str(exc) in ERRORS else 'PARTS_BLOCKED')
