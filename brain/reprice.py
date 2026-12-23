"""Read back actual editable attributes. Only server-owned snapshots are trusted."""
import tempfile
from pathlib import Path
import core_tools as core
from engineering import SLOTS, choices, metric, slot, triple


def read_version(snapshot, family):
    with tempfile.TemporaryDirectory() as folder:
        doc = core.docs(snapshot.write(Path(folder)))
        values = {}
        for name,ref in SLOTS:
            if name != family:
                continue
            part = triple(slot(doc,ref)[0])
            if part not in choices(doc,family,ref):
                raise ValueError('NOT_CATALOG')
            values[ref] = part
        return values, metric(doc,family)


def changes(editor):
    base, current = editor.stack[0], editor.stack[-1]
    original, prev = read_version(base,editor.family)
    active, now = read_version(current,editor.family)
    if not original or len(editor.plans)+1 != len(editor.stack):
        raise ValueError('BAD_HISTORY')
    expected = original.copy()
    for i,plan in enumerate(editor.plans):
        digest=editor.stack[i].digest
        if plan['source']!=digest or plan['target']!=editor.stack[i+1].digest:
            raise ValueError('STALE_PLAN')
        steps=plan.get('steps',[plan])
        if 'steps' in plan and (len(steps)!=2 or {x['ref'] for x in steps}!={'R1','C1'}):
            raise ValueError('BAD_BATCH')
        for step in steps:
            if expected[step['ref']]!=step['old'] or step['source']!=digest:
                raise ValueError('STALE_PLAN')
            expected[step['ref']]=step['new']
            digest=step['target']
        if digest!=plan['target']:
            raise ValueError('STALE_PLAN')
    if expected != active:
        raise ValueError('BOM_DRIFT')
    edits = [dict(ref=r,old=original[r],next=active[r]) for r in sorted(original)
             if original[r]!=active[r]]
    return dict(version=editor.version,baseSha256=base.digest,sha256=current.digest,
                changes=edits,originalMetric=prev,currentMetric=now)


def estimate(q, editor, count, demo, book):
    try:
        meta = changes(editor)
    except (ValueError,KeyError,IndexError,TypeError):
        return core.result('BLOCKED',reason='EDIT_BOM_MISMATCH')
    query = dict(q,count=count)
    if demo:
        ref = core.cost_tiers(query)
        if not ref.get('rows'):
            return ref
        synthetic = {item['supplier']:['1.00','2.00'] for row in ref['rows'] for item in row['items']}
        for e in meta['changes']:
            # Explicit test fixtures, not market data. Baseline remains 1 / 2 CNY.
            if e['old']['Nominal']==e['next']['Nominal']:
                synthetic[e['next']['Supplier']]=['1.00','2.00']
            else:
                synthetic[e['next']['Supplier']] = ['1.25','1.50'] if e['ref']=='R1' else ['0.85','0.95']
        book = dict(prices=synthetic,source='演示单价，原件和同标称换型 1 / 2 元，改值 R1 1.25 / 1.50 元，改值 C1 0.85 / 0.95 元')
    result = core.cost_tiers(query,book,_edits=meta['changes'],_demo=demo)
    if not result.get('rows'):
        return result
    if any('deltaCNY' not in r for r in result['rows']):
        return core.result('BLOCKED',reason='MISSING_DELTA')
    if editor.family=='RC':
        target=q['hz']
        meta['targetHz']=target
        meta['offsetPercent']=round(100*(meta['currentMetric']['value']/target-1),2)
    result.update(editQuote=meta, count=count, demo=demo, sourceOfCount='user',
        scope='当前版本相对原始工程的物料估算。改值会改变电气性能。未含制板、装配及运费，禁止据此下单。')
    result['comparison'].update(functionEquivalence='UNVERIFIED',optimizationEligible=False,
                                allowPurchase=False)
    return result