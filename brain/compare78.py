"""Read-only comparison against the current offline reference, never import old prices."""
from core_tools import check, result
from providers import strict
from supply38 import digest
import procure69


def compare(body):
    check(set(body)=={'op','archive','family','boards','saved'}, 'FIELDS')
    text = body['saved']
    check(type(text) is str and 0 < len(text.encode('utf8')) <= 120000, 'REPORT_FORMAT')
    saved = strict(text.removeprefix('\ufeff'))
    check(type(saved) is dict and set(saved)=={'selected','report'}, 'REPORT_FORMAT')
    old = saved['report']
    check(type(old) is dict and old.get('schema')=='CP69.1' and
          type(old.get('book')) is dict and type(saved['selected']) is str, 'REPORT_FORMAT')
    check(old['book'].get('mode')=='REFERENCE', 'REPORT_SOURCE')
    check(type(old.get('boards')) is int and old['boards']==body['boards'], 'REPORT_COUNT')
    fresh = procure69.respond(dict(op='parts69',family=body['family'],archive=body['archive'],
                                  boards=body['boards'],csv=None))
    check(fresh['status']=='QUOTED','REPORT_PROJECT')
    current = fresh['report']
    check(old.get('sha256')==current['sha256'], 'REPORT_PROJECT')
    check(digest(old.get('book'))==current['bookSHA256']==old.get('bookSHA256'), 'REPORT_BOOK')
    check(digest(old)==digest(current), 'REPORT_DIFF')
    ids = [o['id'] for o in current['options']]
    check(saved['selected'] in ids, 'REPORT_CHOICE')
    return result('MATCHED', selected=saved['selected'], report=current, template=fresh['template'])


def respond(body):
    from studio import fail
    try:
        return compare(body)
    except Exception as exc:
        return fail(str(exc) if str(exc) in ('FIELDS','REPORT_SOURCE','REPORT_COUNT','REPORT_PROJECT',
                    'REPORT_BOOK','REPORT_DIFF','REPORT_CHOICE') else 'REPORT_FORMAT')
