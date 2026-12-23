"""Offline S16–S18 acceptance using the real Studio request contract."""
from pathlib import Path
import sys, json, tempfile, secrets, zipfile, base64
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(ROOT/'scripts/stage9')]
from check_rc1_native import offline, need
from studio import Studio
import core_tools as c
import quality, engineering, channels14, zones14, materials99

CASES=('adc4','node6','adc6','node4')


def verify_file(path,row):
    need(c.bridge.sha(path)==row['sha256'],'HASH')
    with zipfile.ZipFile(path) as z:
        need(set(z.namelist())=={'project2.json',path.stem+'.epru'} and not z.testzip(),'ARCHIVE')
    doc=c.docs(path)
    info=row['study']
    target=info['target']
    need(sum(v['use'] and v['layerType'] in ('TOP','BOTTOM','SIGNAL')
             for _,v in c.items(c.bridge.pcb_of(doc),'LAYER'))==row['layers'],'LAYER_STACK')
    pins=c.pin_map(c.bridge.pcb_of(doc))
    need(len(pins)==len(zones14.anchors(doc)[1])==info['sheet']['pins']==(73 if target=='ADC' else 142),'PINS')
    need(c.audit(path,pins)==info['counts'],'COUNTS')
    need(channels14.filters(doc)==info['filters'],'FILTERS')
    need([x['supplier'] for x in info['filters']]==['C2170129']*4+['UNBOUND']*3+['C57112'],'CHANNELS')
    need(materials99.inspect(doc,target)['rows']==info['materials'],'MATERIALS')
    need(info['params']==next(t for t in c.CATALOG[target] if t['layers']==row['layers']),'LAYERS')
    need(len(info['sheet']['groups'])==4 and len(info['sheet']['positions'])==len(info['materials']),'SHEET')
    g=quality.assess(path)
    need(g['decision']=='GEOMETRY_OK' and not g['issues'] and g['score']==row['score'],'GEOMETRY')
    with tempfile.TemporaryDirectory() as td:
        repeat=Path(td)/path.name
        c.bridge.encode(path,doc,repeat)
        need(c.docs(repeat)==doc,'REOPEN')
    need(row['release'] is False and row['nativeDRC']=='NOT_RUN','STATUS')


def run(key, folder):
    folder.mkdir(parents=True,exist_ok=False)
    family=key[:-1].upper()
    layers=int(key[-1])
    text=('四' if layers==4 else '六')+'层 '+('MCP3008 八路 ADC，3.3 V 供电，48×38 mm。' if family=='ADC'
          else '采集节点，ATtiny84A + MCP3008 + LM75B + 24LC32A + PCA9536，3.3 V 供电，74×54 mm。')
    service=Studio()
    session=dict(session='',revision=0)
    events=[]
    def send(op,want,**kw):
        r=service.respond(dict(session,op=op,**kw))
        need(r['status']==want and r['release'] is False,str((key,op,r['status'],r.get('reason'),r.get('question'))))
        if op=='ask':
            session.update(session=r['session'],revision=r['revision'])
        events.append(dict(op=op,status=want,version=r.get('version'),digest=r.get('sha256'),reason=r.get('reason')))
        return r
    ask=send('ask','VALID',text=text,provider='mock',confirmed=False)
    need(ask['parameters']['layers']==layers,'INPUT')
    original=send('generate','GENERATED')
    need(len(original['materialRows'])==(25 if family=='ADC' else 42),'BASE')
    send('preview','NEEDS_INPUT',version=0,text='CH4 电容改为 15')
    send('preview','UNSUPPORTED',version=0,text='CH8 电容改为 15 nF')
    for v,t in enumerate(['把 CH0 到 CH3 的滤波电容改为 15 nF','CH7 电容换成 0603B103K500NT']):
        p=send('preview','PREVIEW',version=v,text=t)
        active=send('apply','APPLIED',version=v,ticket=p['ticket'])
        need(active['sha256']==p['plan']['target'],'TICKET')
    current=dict(version=2,sha256=active['sha256'])
    send('study','BLOCKED',version=2,sha256=original['sha256'],target='NODE')
    send('study','BLOCKED',version=1,sha256=active['sha256'],target='NODE')
    send('study','BLOCKED',**current,target='BUS')
    saved=[]
    for target in (['ADC','NODE'] if family=='ADC' else ['NODE']):
        result=send('study','CANDIDATE',**current,target=target)
        info=result['study']
        need(result['source']==current['sha256'] and info['filters']==active['graph']['filters'],'INHERIT')
        need(info['target']==target and info['sourceFamily']==family,'TARGET')
        path=folder/result['file']
        path.write_bytes(base64.b64decode(result['archive'],validate=True))
        info.pop('geometry')
        diagram=info.pop('diagram')
        need(sum(k=='NET' for k,*_ in diagram['labels'])==info['sheet']['pins'],'DIAGRAM')
        row=dict(file=path.name,source=result['source'],sha256=result['sha256'],study=info,layers=layers,
                 score=result['quality']['score'],nativeDRC=result['nativeDRC'],release=result['release'])
        verify_file(path,row)
        saved.append(row)
        print(key,path.name,row['score'],info['counts']['pins'],flush=True)
    same=send('inspect','INSPECTED')
    need(same['archive']==active['archive'] and same['version']==2,'SOURCE_CHANGED')
    undo=send('undo','ROLLED_BACK',version=2)
    need(undo['graph']['filters'][-1]['supplier']=='UNBOUND','UNDO')
    send('study','BLOCKED',**current,target='NODE')
    report=dict(case=key,request=text,trace=events,projects=saved,release=False,
                nativeDRC='NOT_RUN',verifiedSavingsCNY=None,realQuote='INCOMPLETE')
    (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    return report


def audit(folder):
    tests=projects=0
    for key in CASES:
        case=folder/key
        r=json.loads((case/'report.json').read_bytes())
        need(r['case']==key and r['release'] is False and r['verifiedSavingsCNY'] is None,'REPORT')
        need([p['study']['target'] for p in r['projects']]==(['ADC','NODE'] if key.startswith('adc') else ['NODE']),'CASES')
        for row in r['projects']:
            need(Path(row['file']).name==row['file'],'PATH')
            verify_file(case/row['file'],row)
            projects+=1
        tests+=len(r['trace'])
    from replay_muse12 import same_design
    for n in (4,6):
        a=next((folder/('adc'+str(n))).glob('CP18_NODE*.epro2'))
        b=next((folder/('node'+str(n))).glob('CP18_NODE*.epro2'))
        need(same_design(a,b),'COMPOSED_NODE')
    print('MATCH',tests,'recorded steps',projects,'verified designs | nativeDRC=NOT_RUN release=false')


if __name__=='__main__':
    sys.addaudithook(offline)
    if sys.argv[1:]==['verify']:
        audit(ROOT/'samples18')
    else:
        folder=ROOT/'results'/('S18_'+secrets.token_hex(4))
        print(folder,flush=True)
        for key in sys.argv[1:] or CASES:
            need(key in CASES,'CASE')
            run(key,folder/key)
        print('OFFLINE_PASS release=false')
