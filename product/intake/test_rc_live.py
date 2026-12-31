import sys,tempfile,copy,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import rc_live as m
if not __debug__: raise SystemExit('assertions required')
folder=m.here/'RFQ_RC'
if not folder.exists():folder=m.here/'closeout/RFQ_RC'
today=m.datetime.now(m.CN).date()
with (folder/'stock.csv').open(encoding='utf-8-sig',newline='') as f:
    cat={r['商城编号']:r for r in m.csv.DictReader(f)}
def connect(token):
    def call(op,request):
        c=request['arguments']['sku']
        return dict(structuredContent=dict(code=c,mpn=cat[c]['厂家料号'],currency='CNY',
            date=str(today),validTo=str(today),taxIncluded=True,stock=1000,moq=10,multiple=25,
            tiers=[dict(start=1,price='0.2'),dict(start=200,price='0.1')]))
    return call,{'price':dict(properties=dict(sku=dict(type='string'),qty=dict(type='integer')))}
with tempfile.TemporaryDirectory() as t:
    result=m.run(folder,['price','sku','qty'],connect,t)
    assert result['verifiedSavings'] is None and not result['release']
    assert len(result['items'])==8 and all(r['status']=='DRAFT_ONLY' for r in result['items'].values())
    assert result['items']['C116693']['unitCNY']=='0.1'
    assert sum(i['net'] for i in result['items'].values())==900
    rec=json.loads(next(Path(t).glob('*/proof/C116693.json')).read_bytes())
    for k,val in [('code','C1166930'),('currency','USD'),('mpn','WRONG'),('taxIncluded',1),
                  ('date','2001-01-01'),('validTo','2001-01-01'),('moq',0),('stock',199),
                  ('tiers',[{'start':201,'price':1}]),('tiers',[{'start':1,'price':'NaN'}])]:
        r=copy.deepcopy(rec);r['result']['structuredContent'][k]=val
        try:m.parse(r,cat['C116693'],200,today,{})
        except ValueError: pass
        else:raise AssertionError(k)
print('MATCH simulated responses only, 8 quantities, 10 rejections | no real price')
