"""Compare one catalog-only swap against the active version using one immutable request."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import core_tools as c
import engineering as e
from reprice import estimate

def summary(row):
    return {k:row.get(k) for k in ('tier','width','height','totalCNY','note','block','excluded','unboundRefs')}

def calculate(params,editor,count,demo,book):
    snapshot=editor.stack[-1]
    base=dict(version=editor.version,sha256=snapshot.digest,count=count,demo=demo,tiers=[],
        realQuote='INCOMPLETE',verifiedSavingsCNY=None,allowPurchase=False,
        nativeDRC='NOT_RUN',scope='MATERIALS_ONLY',optimizationEligible=False)
    def result(reason,**kw):
        return c.result('ASSESSMENT',**base,reason=reason,**kw)
    if editor.family not in ('RC','LED'):
        return result('该模板尚无三档价格覆盖。')
    a=estimate(params,editor,count,demo,book)
    if not a.get('rows'):return result('当前价格表无法核算。')
    base['tiers']=[summary(r) for r in a['rows']]
    if editor.family!='RC':
        return result('没有已验证的同标称替代候选。')
    with TemporaryDirectory() as folder:
        path=snapshot.write(folder)
        doc=c.docs(path)
        old=e.triple(e.slot(doc,'C1')[0])
        candidates=[v for v in e.choices(doc,'RC','C1') if v!=old and v['Nominal']==old['Nominal']]
        if len(candidates)!=1:return result('当前 C1 无唯一的同标称候选。')
        part=candidates[0]
        command='C1 换成 '+part['Value']
        response,new=e.build(snapshot,'RC',command,'CP15_RC_'+snapshot.digest[:10])
        e.check(new is not None and response['plan']['before']==response['plan']['after'],'METRIC')
    trial=deepcopy(editor)
    trial.stack=editor.stack+[new]
    trial.plans=editor.plans+[response['plan']]
    trial.version+=1
    b=estimate(params,trial,count,demo,book)
    if not b.get('rows'):return result('候选价格表不完整。')
    def extract(x):
        row=e.one(r for r in x['rows'] if r['tier']=='standard')
        fixed=[r for r in row['lines'] if 'C1' not in r['refs']]
        line=e.one(v for v in row['lines'] if v['refs']==['C1'])
        return row,fixed,line
    r1,other1,i1=extract(a)
    r2,other2,i2=extract(b)
    e.check(other1==other2 and i1['required']==i2['required']==count and
            (r1['width'],r1['height'])==(r2['width'],r2['height'])==(params['width'],params['height'])
            and i1['supplier']==old['Supplier'] and i2['supplier']==part['Supplier'],'BASIS_DRIFT')
    left,right=i1['amountCNY'],i2['amountCNY']
    delta=None if left is None or right is None else format(Decimal(right)-Decimal(left),'.2f')
    eq=not demo and not r1['unboundRefs'] and not r2['unboundRefs'] and not r1['block'] and not r2['block']
    totals=[r1['totalCNY'],r2['totalCNY']]
    difference=format(Decimal(totals[1])-Decimal(totals[0]),'.2f') if eq and None not in totals else None
    return result('仅按标称值筛选。容差、直流偏压、焊盘、库存及税运均需复核。',
        candidate=dict(command=command,original=i1,alternative=i2,lineDelta=delta,
                       boardDelta=difference,unchangedLines=len(other1),metric=response['plan']['after'],
                       nominal=part['Nominal'],sameGeometry=True,equivalence='UNVERIFIED',
                       priceAsOf=a.get('priceAsOf','UNKNOWN'),baseline='CURRENT_STANDARD'))
