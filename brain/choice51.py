"""One fully priced CP42 alternative under S45's unchanged brand and USD limits."""
import json
import re
from decimal import Decimal

import board48 as board
import mixed31 as mixed
import optimize39
from core_tools import check, result
from supply38 import digest

ISSUES = {'NO_OPTION', 'BASE_GAP', 'STALE', 'BASE_RECORD', 'CAP', 'CHOICE_FORMAT',
          'DIFFERENT_TERMS', 'NOT_CHEAPER', 'DESIGN', 'CHOICE_MATCH', 'FIELDS'}


def eligible(project, receipt):
    plan = optimize39.plan(project, receipt['boards'], [], 'strict')
    book, = plan['books']
    check(book['book']['currency'] == 'USD' and
          book['book']['bookSHA256'] == receipt['bookSHA256'], 'BASE_RECORD')
    options = [v for v in book['candidates'] if v['eligible'] and v['changes']
               and v['origin']['allMainland'] and v['minResistorVoltage'] >= receipt['minResistorVoltage']
               and v['total']['scenarioBOM'] <= receipt['budget']]
    # Only offer a unique alternative. Do not rank unquoted variants by USD component cost.
    check(len(options) == 1, 'NO_OPTION')
    option = options[0]
    variant, = [v for v in optimize39.scenarios(project, 'strict') if v['spec'] == option['spec']]
    return option, variant


def prepare(project, packet):
    record, versions = board.source(project, packet['proof45'])
    q = packet['quote']
    original = board.evaluate(q, record, versions, packet['proof45']['ticket'])
    check(digest(dict(proof45=packet['proof45'], quote=q, report=original, ticket=digest(original)))
          == digest(packet), 'BASE_RECORD')
    check(original['scenario'] == 'CALCULATED', 'BASE_GAP')
    option, variant = eligible(project, record)
    book = q['materials']
    extra = {row['supplier']: row['model'] for row in variant['rows'] if row['supplier'] not in book['offers']}
    template = dict(schema='CP51.1', mode=q['mode'], baseTicket=packet['ticket'], boards=q['boards'],
                    unitScale=10000, materialVendor=book['vendor'], serviceVendor=q['batches']['C']['vendor'],
                    file=variant['file'], **{k:book[k] for k in board.BASIS},
                    offers={k:dict(model=model, stockSnapshot=None, moq=None, multiple=None,
                                   tiers=[[None,None]], evidenceSHA256='') for k,model in extra.items()},
                    amounts=dict.fromkeys(board.FEES), evidenceSHA256='')
    return record, versions, option, variant, template


def demo(template):
    check(template['mode'] == 'DEMO', 'DIFFERENT_TERMS')
    offers = {k:dict(v, stockSnapshot=1000000, moq=1, multiple=1, tiers=[[1,250]],
                     evidenceSHA256=digest(['DEMO',k])) for k,v in template['offers'].items()}
    return dict(template, offers=offers, amounts=dict(pcb=300000, assembly=300000, shipping=80000, other=0),
                evidenceSHA256=digest(['DEMO',template['file']]))


def compare(packet, context, addon, cap):
    record, versions, option, variant, template = context
    check(type(cap) is str and re.fullmatch(r'(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,4})?', cap)
          and Decimal(cap)>0, 'CAP')
    limit = int(Decimal(cap)*10000)
    fixed = set(template) - {'offers','amounts','evidenceSHA256'}
    check(set(addon)==set(template) and all(type(addon[k]) is type(template[k])
          and addon[k]==template[k] for k in fixed), 'DIFFERENT_TERMS')
    check(type(addon['offers']) is dict and addon['offers'].keys() <= template['offers'].keys(),
          'DIFFERENT_TERMS')
    q = packet['quote']
    # Keep A/B unchanged. Substitute D into the S48 pricing engine's final slot.
    materials = q['materials']
    needed = {r['supplier'] for v in (versions['A'],versions['B'],variant) for r in v['rows']}
    offers = {k:v for k,v in materials['offers'].items() if k in needed}
    offers.update(addon['offers'])
    batch = dict(q['batches']['C'], file=variant['file'], amounts=addon['amounts'],
                 evidenceSHA256=addon['evidenceSHA256'])
    priced = board.evaluate(dict(q, materials=dict(materials,offers=offers),
                                 batches=dict(q['batches'], C=batch)), record,
                            dict(versions,C=variant), q['receiptTicket'])
    current = packet['report']['stages']['C']
    alt = priced['stages']['C']
    total = alt['total']
    diff = None if total is None else total-current['total']
    decision = ('INCOMPLETE' if diff is None else 'OVER_BUDGET' if min(total,current['total'])>limit
                else 'KEEP' if diff>=0 else 'PREVIEW')
    return dict(**board.ZERO, schema='CP51R.1', source=priced['source'], baseTicket=packet['ticket'],
                addonDigest=digest(addon), beforeSHA256=record['finalSHA256'], boards=record['boards'],
                currency='CNY', unitScale=10000, cap=limit, current=current, alternative=alt,
                delta=diff, headroom=None if total is None else limit-total,
                componentUSD=option['total']['scenarioBOM'], limitUSD=record['budget'],
                changes=option['changes'], mainland=option['origin']['mainland'],
                minResistorVoltage=option['minResistorVoltage'], decision=decision,
                nativeStatus='PENDING', mechanicalFit='UNVERIFIED')


def validate_design(src, target, variant):
    check(target['spec']==variant['spec'] and target['rows']==variant['rows']
          and target['origin']['allMainland'] and target['file']==variant['file'], 'DESIGN')
    check(all(src[k]==target[k] for k in ('geometry','diagram','connectors','counts'))
          and mixed.contract(src['spec'])[0]==mixed.contract(target['spec'])[0], 'DESIGN')


def respond(body):
    from studio import fail
    try:
        action = body['action']
        keys = {'op','action','archive','raw'}
        replay = action=='replay'
        if action in ('preview','confirm'):
            keys.update(('addon','cap'))
        if action=='confirm':
            keys.add('ticket')
        check(action in ('template','preview','confirm','replay') and set(body)==keys,'FIELDS')
        opened = mixed.recover(body['archive'])
        saved = board.parse(body['raw'], 440000 if replay else 160000)
        src = mixed.recover(saved['baseArchive']) if replay else opened
        packet = saved['base'] if replay else saved
        context = prepare(src, packet)
        template = context[-1]
        if action=='template':
            return result('TEMPLATE', template=template)
        if replay:
            addon, cap = saved['addon'], saved['cap']
        else:
            addon = demo(template) if body['addon']=='DEMO' else board.parse(body['addon'],48000)
            cap = body['cap']
        report = compare(packet, context, addon, cap)
        ticket = digest(report)
        if action=='preview':
            return result('PREVIEW', report=report, ticket=ticket)
        check(report['decision']=='PREVIEW','NOT_CHEAPER')
        if not replay:
            check(body['ticket']==ticket, 'STALE')
        variant = context[3]
        target = opened if replay else mixed.generate(variant['spec'])
        validate_design(src, target, variant)
        if not replay:
            check(mixed.recover(target['archive'])==target,'DESIGN')
        receipt = dict(baseArchive=src['archive'], base=packet, addon=addon, cap=cap,
                       report=report, ticket=ticket, finalSHA256=target['sha256'])
        if replay:
            check(digest(receipt)==digest(saved),'CHOICE_MATCH')
            return result('MATCH', report=report, sha256=target['sha256'])
        check(len(json.dumps(receipt,ensure_ascii=False).encode())<=440000,'CHOICE_FORMAT')
        return result('GENERATED', project=target, receipt=receipt)
    except Exception as exc:
        if body.get('action')=='replay':
            return fail('CHOICE_MATCH')
        return fail(str(exc) if str(exc) in ISSUES | board.ISSUES else 'CHOICE_FORMAT')
