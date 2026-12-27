"""Constrained CP42 channel edits. Reference components only, never a purchase order."""
import re
import unicodedata
from decimal import Decimal

import connector35
import flow33
import mixed31 as m
import optimize39
from core_tools import check, result
from supply38 import digest

# Keep quantity and currency explicit. Never infer a budget from a missing clause.
LIMIT = re.compile(r'([1-9]\d{0,3}|10000)套(?:元件|物料)(?:总价|预算)(?:不超过|上限|≤|<=)?'
                   r'((?:0|[1-9]\d{0,6})(?:\.\d{1,4})?)(?:美元|USD)', re.I)
POLICY = {'限大陆品牌', '仅大陆品牌', '全部用大陆品牌', '只用大陆品牌'}


def parse(text, spec):
    check(type(text) is str and 0 < len(text) <= 240, 'BUDGET_TEXT')
    raw = unicodedata.normalize('NFKC', text).strip().rstrip('。')
    clauses = [s.strip() for s in re.split('[,;、]', raw)]
    check(len(clauses) >= 3 and clauses[-2] in POLICY, 'BUDGET_TEXT')
    cap = LIMIT.fullmatch(clauses[-1])
    check(cap and Decimal(cap[2]) > 0, 'BUDGET_TEXT')
    edits = clauses[:-2]
    if edits == ['保持电路']:
        target = dict(spec)
    else:
        check(all(re.match(r'^(?:把|将)?(?:CH|通道)[1-4]', s, re.I) for s in edits), 'BUDGET_TEXT')
        target = flow33.interpret(','.join(edits), spec)
    return target, int(cap[1]), int(Decimal(cap[2]) * 10000)


def complete(total):
    check(not total['missing'] and total['scenarioBOM'] is not None, 'BUDGET_GAP')
    check(sum(line['subtotal'] for line in total['lines'].values()) == total['scenarioBOM'], 'PRICE_DRIFT')
    return total['scenarioBOM']


def calculate(src, text):
    check('header' in src['spec'], 'BUDGET_HEADER')
    spec, boards, cap = parse(text, src['spec'])
    # A = imported file, B = user changes only, C = same new circuit with substitute parts.
    edited = m.generate(spec) if spec != src['spec'] else src
    plan = optimize39.plan(edited, boards, [], 'strict')
    row, = plan['books']
    book, best = row['book'], row['winner']
    check(book['currency'] == 'USD' and book['source'] == 'LCSC_PUBLIC_CACHE', 'PRICE_DRIFT')
    original = connector35.priced(src, boards, book['prices'], None)
    a, b = complete(original), complete(row['baseline'])
    check(best and best['origin']['allMainland'], 'BUDGET_GAP')
    c = complete(best['total'])
    check(c - b == best['delta'], 'PRICE_DRIFT')
    if best['changes']:
        final = optimize39.apply(edited, plan, book['vendor'])['project']
    else:
        final = edited
    check(final['spec']['lanes'] == spec['lanes'] and final['origin']['allMainland'], 'BUDGET_TARGET')
    check(m.contract(spec)[0] == m.contract(final['spec'])[0], 'BUDGET_TARGET')
    final_price = connector35.priced(final, boards, book['prices'], None)
    check(complete(final_price) == c, 'PRICE_DRIFT')
    pins, next_pins = (m.contract(p['spec'])[0] for p in (src, edited))
    delta = {pin:[pins.get(pin), next_pins.get(pin)] for pin in sorted(pins.keys() | next_pins.keys())
             if pins.get(pin) != next_pins.get(pin)}
    decision = 'OVER_BUDGET' if c > cap else 'KEEP' if src['spec'] == final['spec'] else 'READY'
    report = dict(schema='CP45.1', text=text, boards=boards, budget=cap, currency='USD', unitScale=10000,
                  source=book['source'], bookSHA256=book['bookSHA256'], sourceSpec=src['spec'],
                  beforeFile=src['file'], beforeSHA256=src['sha256'], targetSpec=spec, finalSpec=final['spec'],
                  finalFile=final['file'], finalSHA256=final['sha256'], before=a, edited=b, final=c,
                  circuitDelta=b-a, sourcingDelta=c-b, headroom=cap-c, decision=decision,
                  prices=[original['lines'], row['baseline']['lines'], final_price['lines']],
                  pinChanges=delta, substitutions=best['changes'], counts=final['counts'],
                  eligible=row['eligible'], mainland=final['origin']['mainland'],
                  minResistorVoltage=best['minResistorVoltage'], scope='COMPONENTS_ONLY',
                  boardQuote='INCOMPLETE', verifiedSavings=None, release=False, allowPurchase=False,
                  nativeStatus=final['native']['status'], mechanicalFit='UNVERIFIED')
    return report, final


def verify(project, receipt):
    # Receipt is a reproducible comparison, not a signature or proof of ownership.
    check(type(receipt) is dict and set(receipt) == {'report','ticket'}, 'RECEIPT_MISMATCH')
    r = receipt['report']
    check(r['finalSHA256'] == project['sha256'] and r['finalSpec'] == project['spec']
          and r['decision'] == 'READY', 'RECEIPT_MISMATCH')
    src = m.generate(m.validate(r['sourceSpec']))
    expected, final = calculate(src, r['text'])
    check(final['rows'] == project['rows'] and final['spec'] == project['spec'], 'RECEIPT_MISMATCH')
    # Only the reopened file is present. The historical byte hash remains a declaration.
    check(re.fullmatch('[0-9a-f]{64}', r['beforeSHA256']), 'RECEIPT_MISMATCH')
    expected.update(beforeSHA256=r['beforeSHA256'], finalSHA256=project['sha256'])
    check(digest(expected) == receipt['ticket'] == digest(r), 'RECEIPT_MISMATCH')
    return result('MATCH', sha256=project['sha256'], report=expected, originalBytesVerified=False)


def respond(body):
    from studio import fail
    try:
        src = m.recover(body['archive'])
    except Exception:
        return fail('UNSUPPORTED_IMPORT')
    try:
        if set(body) == {'op','archive','receipt'}:
            return verify(src, body['receipt'])
        check(set(body) in ({'op','archive','text'}, {'op','archive','text','confirm'}), 'FIELDS')
        report, final = calculate(src, body['text'])
        ticket = digest(report)
        if 'confirm' not in body:
            return result('PREVIEW', report=report, ticket=ticket)
        check(ticket == body['confirm'], 'STALE')
        check(report['decision'] == 'READY', 'BUDGET_BLOCKED')
        check(m.recover(final['archive']) == final, 'BUDGET_TARGET')
        return result('GENERATED', project=final, receipt=dict(report=report, ticket=ticket))
    except Exception as exc:
        if 'receipt' in body:
            return fail('RECEIPT_MISMATCH')
        known = {'BUDGET_GAP','BUDGET_TEXT','BUDGET_HEADER','BUDGET_BLOCKED','NO_CHANGE','STALE',
                 'DUPLICATE_OR_RANGE','UNSUPPORTED_TEXT','FAMILY','FIELDS','PRICE_DRIFT'}
        return fail(str(exc) if str(exc) in known else 'BUDGET_TARGET')
