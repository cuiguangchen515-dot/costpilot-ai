"""Exercise the production dispatcher from a blank CP63 design. No model, HTTP or browser."""
import base64
import csv
from copy import deepcopy
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'brain'), str(Path(__file__).resolve().parent)]
from accept72 import blocked, context, generated, plan, confirm, rpc
from check78 import audit, match, request, ORIGINAL, CHOICE
from dialog72 import parse
from supply38 import digest


def quote(p, count, choice):
    result = request(op='parts69',family='CP63',boards=count,archive=p['archive'],csv=None)
    assert result['status']=='QUOTED',result.get('reason')
    audit(result['report'],p,count)
    return dict(report=result['report'],selected=choice)


def save(folder, name, project, value):
    if folder:
        (folder/(name+'.epro2')).write_bytes(base64.b64decode(project['archive']))
        (folder/(name+'.json')).write_bytes(json.dumps(value,ensure_ascii=False,indent=2).encode())


def candidate_csv(saved):
    report = saved['report']
    choice = next(o for o in report['options'] if o['id']==saved['selected'])
    target = io.StringIO(newline='')
    out = csv.writer(target)
    out.writerow('ref,original,code,model,brand,boards,projectSHA256,review'.split(','))
    for row in choice['rows']:
        k = row['supplier']
        out.writerow([row['ref'],row['original'],k,row['model'],report['parts'][k]['label'],
                      report['boards'],report['sha256'],'KEEP' if k==row['original'] else 'REVIEW_REQUIRED'])
    return target.getvalue().encode('utf-8-sig')


def run(folder=None):
    if not __debug__:
        raise ValueError('Disable -O')
    if folder:
        folder.mkdir(parents=True,exist_ok=False)
    for family,text,want in [
            ('CP63','生成100套PA2接LED','LED'), ('CP63','生成100套U1.3状态灯','LED'),
            ('CP63','PA2 改为 ADC 输入 100 套','ADC'), ('CP63','使用ADC采样共100套','ADC'),
            ('CP60','生成100套三倍增益','G3'), ('CP60','两倍增益100套','G2'),
            ('CP66','4L 100套','4L'), ('CP66','双层PCB共100套','2L')]:
        assert parse(family,text,None)==(want,100),text
    blank = context(None,'CP63')
    for text,reason in [('0套','COUNT'),('10001套','COUNT'),('1 00套','TEXT'),
                        ('生成100套PA2接LED并自动下单','UNSUPPORTED'),('100套，200套','CONFLICT'),
                        ('PA2改为ADC输入0.5套','UNSUPPORTED')]:
        blocked(plan(blank,text),reason)
    first = plan(blank,'PA2 改为 ADC 输入 100 套')
    assert first['info']['kind']=='CREATE' and first['info']['referenceUSD10000']==347800
    adc = generated(blank,first)['project']
    before = digest(adc)
    baseline = quote(adc,100,ORIGINAL)
    save(folder,'adc',adc,baseline)
    c = context(adc,'CP63')
    blocked(plan(c,'PA2 同时接 ADC 和 LED'),'PIN_CONFLICT_3')
    pending = plan(c,'PA2改为状态灯')
    assert rpc(action='cancel',ticket=pending['ticket'])['status']=='CANCELLED'
    blocked(confirm(c,pending),'STALE')
    assert digest(adc)==before
    print('S76 MATCH | blank to ADC | 8 quantity expressions | conflict, cancel and stale | 34.7800 USD',flush=True)
    change = plan(c,'PA2 改为状态灯')
    info = change['info']
    assert info['before']==adc['sha256'] and info['added']==['D1','R3'] and info['removed']==['J5']
    assert info['verifiedSavings'] is None and info['referenceUSD10000']==336600
    result = generated(c,change)
    led = result['project']
    assert led['sha256']!=adc['sha256'] and digest(adc)==before
    for project,net in [(adc,'ADC_IN'),(led,'LED_IO')]:
        for records in [project['diagram']['terminals'],project['geometry']['pads']]:
            assert [v[1] for v in records if v[0]=='U1.3']==[net]
    chosen = quote(led,100,CHOICE)
    save(folder,'led',led,chosen)
    if folder:
        (folder/'led-design.json').write_bytes(json.dumps(result['receipt'],ensure_ascii=False).encode())
        (folder/'led.csv').write_bytes(candidate_csv(chosen))
    print('S77 MATCH | PA2 ADC_IN to LED_IO | 6 reference options | 33.6600 vs 32.8300 USD | no verified savings',flush=True)
    raw = led['archive']
    def reopen(archive):
        return request(op='mcu63',action='open',archive=archive,boards=100)
    blocked(reopen(raw[:-64]),'MCU_BLOCKED')
    opened = reopen(raw)['project']
    for field in ('archive','sha256','diagram','geometry','rows','quote'):
        assert opened[field]==led[field],field
    saved = json.dumps(chosen,ensure_ascii=False)
    blocked(match(opened,json.dumps(baseline)),'REPORT_PROJECT')
    blocked(match(opened,saved,200),'REPORT_COUNT')
    blocked(match(opened,'{"report":{},"report":{}}'),'REPORT_FORMAT')
    blocked(match(opened,'x'*120001),'REPORT_FORMAT')
    for why,edit in [
        ('REPORT_CHOICE',lambda x:x.update(selected='unknown')),
        ('REPORT_SOURCE',lambda x:x['report']['book'].update(mode='SUBMITTED')),
        ('REPORT_BOOK',lambda x:x['report']['book'].update(vendor='other')),
        ('REPORT_DIFF',lambda x:x['report']['options'][1].update(amount=1)),
        ('REPORT_DIFF',lambda x:x['report'].update(release=0))]:
        invalid = deepcopy(chosen)
        edit(invalid)
        blocked(match(opened,json.dumps(invalid)),why)
    restored = match(opened,saved)
    assert restored['status']=='MATCHED' and restored['selected']==CHOICE
    assert digest(restored['report'])==digest(chosen['report'])
    save(folder,'reopened',opened,dict(selected=restored['selected'],report=restored['report']))
    ctx = context(opened,'CP63')
    preview = plan(ctx,'套数改为200套')
    assert preview['info']['kind']=='QUANTITY' and preview['info']['referenceUSD10000']==599600
    twice = generated(ctx,preview)['project']
    assert twice['archive']==raw and twice['sha256']==led['sha256']
    save(folder,'led200',twice,quote(twice,200,ORIGINAL))
    print('S78 MATCH | damaged archive + 9 rejected reports | recovery | 200 sets 59.9600 USD | unchanged project | release=false')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)>2:
        raise SystemExit('accept78.py [new-test-directory]')
    run(Path(sys.argv[1]) if len(sys.argv)==2 else None)
