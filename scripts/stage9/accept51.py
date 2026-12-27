"""S49-51 acceptance. Synthetic fee scenarios only, no supplier calls."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from accept48 import FILE, load, rpc, studio, strict
import choice51 as x

NAME = 'CP42_TVL_F_G.epro2'
RECEIPT = 'S51_'+NAME+'_choice.json'


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))


def call(archive, action, raw, **kw):
    req = dict(op='choice51', action=action, archive=archive, raw=encode(raw), **kw)
    data = encode(req).encode()
    assert len(data)<=1080000
    answer = json.loads(encode(studio.handle_reopen(data)))
    assert answer['release'] is False
    return answer


def rejected(fn, why):
    try:
        fn()
    except ValueError as e:
        assert str(e)==why, e
    else:
        raise AssertionError(why)


def tests(folder, out=None):
    src, proof = load(folder)
    packet = strict((folder/('S48_'+FILE+'_record.json')).read_bytes())
    assert packet['proof45']==proof
    project = x.mixed.recover(src)
    ctx = x.prepare(project, packet)
    record, versions, option, variant, template = ctx
    assert template['file']==NAME and template['boards']==100 and list(template['offers'])==['C2906982']
    assert option['origin']['mainland']==14 and option['total']['scenarioBOM']==137100
    assert variant['changes']==[dict(value='10k',refs=['R11','R12','R21','R23'],old='C115324',new='C2906982')]
    rejected(lambda:x.eligible(project,dict(record,budget=135000)), 'NO_OPTION')
    assert template['offers']['C2906982']['stockSnapshot'] is None
    demo = x.demo(template)
    rejected(lambda:x.demo(dict(template,mode='USER')), 'DIFFERENT_TERMS')
    print('S49 MATCH | strict brand, USD cap, one equivalent alternative, 4 refs, DEMO isolation',flush=True)

    def change(*keys):
        copy = deepcopy(demo)
        sub = copy
        for k in keys[:-2]:
            sub = sub[k]
        sub[keys[-2]] = keys[-1]
        return copy

    def compare(addon,cap='170'):
        return x.compare(packet,ctx,addon,cap)

    # Exercise a fully synthetic USER import independently of DEMO mode.
    user = deepcopy(packet)
    quote = user['quote']
    quote['mode']='USER'
    for group in [quote['materials'], *quote['batches'].values()]:
        group.update(vendor='FIXTURE',terms='SYNTHETIC ONLY')
    user['report']=x.board.evaluate(quote,record,versions,quote['receiptTicket'])
    user['ticket']=x.digest(user['report'])
    custom=x.prepare(project,user)
    supplement=dict(custom[-1],offers=demo['offers'],amounts=demo['amounts'],evidenceSHA256='a'*64)
    assert x.compare(user,custom,supplement,'170')['source']=='USER_UNVERIFIED'
    rejected(lambda:x.compare(user,custom,demo,'170'),'DIFFERENT_TERMS')
    baseline = compare(demo)
    assert baseline['current']['total']==1730000 and baseline['alternative']['total']==1670000
    assert baseline['alternative']['components']==990000 and baseline['delta']==-60000
    assert baseline['decision']=='PREVIEW' and baseline['headroom']==30000
    assert baseline['boardQuote']=='INCOMPLETE' and baseline['verifiedSavings'] is None
    assert baseline['nativeStatus']=='PENDING' and not baseline['release'] and not baseline['allowPurchase']
    assert compare(demo,'167')['decision']=='PREVIEW'
    assert compare(demo,'166.9999')['decision']=='OVER_BUDGET'
    for amount in ('0','-1','1e2','1.00001',True,170):
        rejected(lambda:compare(demo,amount),'CAP')
    for key,value in [('baseTicket','a'*64),('boards',101),('date','2026-01-02'),('mode','USER'),
                      ('taxIncluded',1),('materialVendor','B'),('serviceVendor','D'),
                      ('file',FILE),('currency','USD'),('terms','other')]:
        rejected(lambda:compare(change(key,value)),'DIFFERENT_TERMS')
    rejected(lambda:compare(change('offers','C2286',{})),'DIFFERENT_TERMS')
    rejected(lambda:compare(change('amounts','pcb',-1)),'AMOUNT')
    rejected(lambda:compare(change('offers','C2906982','model','wrong')),'MATERIALS')
    tie = change('amounts','assembly',360000)
    assert compare(tie,'173')['decision']=='KEEP'
    assert compare(change('amounts','assembly',370000),'200')['decision']=='KEEP'
    short = change('offers','C2906982','stockSnapshot',399)
    missing = change('amounts','assembly',None)
    for gap in (short,missing,change('offers',{})):
        r = compare(gap)
        assert r['decision']=='INCOMPLETE' and r['delta'] is None and r['alternative']['total'] is None
    multiple = compare(change('offers','C2906982','multiple',300))
    assert multiple['alternative']['lines']['C2906982']['orderQty']==600
    print('S50 MATCH | 173 to 167 CNY, cap, tie, gap, stock, terms, fee, SKU, shared-offer lock',flush=True)
    assert call(src,'template',packet)['template']==template
    damaged=deepcopy(packet)
    damaged['report']['stages']['C']['total']=1
    damaged['ticket']=x.digest(damaged['report'])
    assert call(src,'preview',damaged,addon='DEMO',cap='170')['reason']=='BASE_RECORD'
    preview = call(src,'preview',packet,addon='DEMO',cap='170')
    assert preview['report']==baseline and 'project' not in preview
    stale = call(src,'confirm',packet,addon='DEMO',cap='171',ticket=preview['ticket'])
    assert stale['reason']=='STALE' and 'project' not in stale
    blocked = call(src,'confirm',packet,addon=encode(short),cap='170',ticket='bad')
    assert blocked['reason']=='NOT_CHEAPER' and 'project' not in blocked
    issued = call(src,'confirm',packet,addon=encode(demo),cap='170',ticket=preview['ticket'])
    assert issued['status']=='GENERATED'
    target,receipt = issued['project'],issued['receipt']
    assert target['file']==NAME and target['sha256']!=project['sha256']
    assert target['counts']['pins']==28 and target['counts']['nets']==8
    replay = call(target['archive'],'replay',receipt)
    assert replay['status']=='MATCH' and replay['report']==baseline
    assert call(src,'replay',receipt)['reason']=='CHOICE_MATCH'
    bad = deepcopy(receipt)
    bad['report']['alternative']['total']=0
    bad['ticket']=x.digest(bad['report'])
    assert call(target['archive'],'replay',bad)['reason']=='CHOICE_MATCH'
    print('S51 MATCH | confirmation, stale, refusal, geometry, BOM, nets, archive replay, wrong file, modified total',flush=True)
    if out:
        out.mkdir(parents=True,exist_ok=True)
        (out/NAME).write_bytes(base64.b64decode(target['archive']))
        for name,obj in {RECEIPT:receipt,'altered51.json':bad,'short51.json':short,'tie51.json':tie,
                         'missing51.json':missing,'demo51.json':demo,'wrong_day51.json':change('date','2026-01-02'),
                         'fixture51.json':dict(project=project,packet=packet,preview=preview,issued=issued,
                             replay=replay,template=template,over=compare(demo,'166'),gap=compare(short))}.items():
            (out/name).write_text(encode(obj),encoding='utf8')


if __name__=='__main__':
    if not __debug__:raise SystemExit('No -O')
    tests(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'cases',Path(sys.argv[2]) if len(sys.argv)>2 else None)
