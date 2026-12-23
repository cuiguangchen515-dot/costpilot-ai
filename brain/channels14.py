"""Bounded CH0..CH7 filter edits on the qualified ADC and NODE layouts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import re,json,math
import engineering as e
from engineering import core as c,check
import quality

BASE=dict(Value='10n X7R 16V',Nominal='10n',Supplier='UNBOUND')
def bank(doc):
    lib=c.HERE/'templates'/'CP73_TIMER_NATIVE.epro2'
    check(c.bridge.sha(lib)==json.loads((c.HERE/'templates'/'source.json').read_bytes())['TIMER']['sha256'],'TEMPLATE')
    source=c.docs(lib)
    ten=e.slot(source,'C2')[0]
    check(ten['Nominal']=='10n' and ten['Supplier']=='C57112','CATALOG')
    pads=e.footprint(source,ten)[1]
    for i in range(10,18):
        part=e.slot(doc,'C'+str(i))[0]
        check(part['Origin Footprint']=='CostPilot:CP84_C' and e.footprint(doc,part)[1]==pads,'PAD_SHAPE')
    return {'10NF':BASE,ten['Value']:e.triple(ten),'15NF':e.c5_part(),e.C5_MPN:e.c5_part()}

def hz(value):
    return round(1/(2*math.pi*1000*e.VALUES[value]),3)

def filters(doc):
    graph=e.graph(doc)['parts']
    rows=[]
    for i in range(8):
        ref='C'+str(10+i)
        cap,res=graph[ref],graph['R'+str(10+i)]
        key='CH'+str(i)
        check(res['nominal']=='1k' and res['pins']=={'1':key,'2':'A'+str(i)}
              and cap['pins']=={'1':key,'2':'GND'} and cap['nominal'] in ('10n','15n'),'CHANNEL')
        rows.append(dict(channel=key,ref=ref,hz=hz(cap['nominal']),nominal=cap['nominal'],supplier=cap['supplier']))
    return rows

def parse_edits(text):
    """Parse the entire request or reject it. Never apply only the first valid clause."""
    clauses=re.split(r'\s*(?:[，,；;]\s*(?:同时|并且|并|再)?|同时|并且)\s*',text.strip())
    requested={}
    token=r'CH[0-7](?:\s*(?:到|至|[-~～])\s*(?:CH)?[0-7])?'
    for clause in clauses:
        m=re.fullmatch(rf'(?:请\s*)?(?:把|将)?\s*({token}(?:\s*(?:、|和|与|及)\s*{token})*)'
                       r'\s*的?\s*(?:滤波)?电容\s*(?:改为|设为|换成|改成|恢复为)\s*'
                       r'([a-zA-Z0-9]+(?:\s*nF)?)\s*。?',clause,re.I)
        if not m:
            return c.unsupported('请完整指定 CH0 至 CH7 的电容，例如 CH0、CH2 电容改为 15 nF。'),None
        raw=''.join(m[2].upper().split())
        if raw.isdigit():
            return c.result('NEEDS_INPUT',question='请补充电容单位 nF。'),None
        for group in re.split('[、和与及]',m[1]):
            ids=[int(n) for n in re.findall('[0-7]',group)]
            if ids[0]>ids[-1]:
                return c.unsupported('通道范围须从小到大。'),None
            for i in range(ids[0],ids[-1]+1):
                if i in requested:
                    return c.result('NEEDS_INPUT',question=f'CH{i} 重复出现，请每路只指定一次。'),None
                requested[i]=raw
    return None,requested


def build_filters(snapshot,family,text,title):
    error,requested=parse_edits(text)
    if error:return error,None
    with TemporaryDirectory() as folder:
        src=snapshot.write(folder)
        before=c.docs(src)
        opts=bank(before)
        if not all(raw in opts for raw in requested.values()):return c.unsupported('仅支持 10 nF 原规格、15 nF 候选或列表中的确切型号。'),None
        rows=filters(before)
        graph=e.graph(before)
        doc=deepcopy(before)
        steps=[]
        for i,raw in sorted(requested.items()):
            replacement=opts[raw]
            ref=rows[i]['ref']
            old=e.triple(e.slot(before,ref)[0])
            check(old in opts.values(),'BASE_PART')
            if old==replacement:continue
            e.amend(doc,ref,replacement,title)
            metric=lambda n:dict(label='单路理想截止频率',unit='Hz',value=hz(n))
            steps.append(dict(ref=ref,channel='CH'+str(i),old=old,new=replacement,
                impact=e.impact(graph,ref),before=metric(old['Nominal']),after=metric(replacement['Nominal'])))
        if not steps:return c.unsupported('所选通道已经使用该规格。'),None
        def caption(d):
            return e.one(v for _,v in c.items(c.page(d),'TEXT') if 'Analog inputs' in v['value'])
        cap=caption(doc)
        prefix=cap['value'].split('   /   ')[0]
        labels=sorted({x['nominal'] for x in filters(doc)})
        cap['value']=prefix+'   /   1k and '+' + '.join(labels)+' low-pass filters'
        dest=Path(folder)/(title+'.epro2')
        c.bridge.encode(src,doc,dest)
        actual=c.docs(dest)
        check(actual==doc and filters(actual)==filters(doc),'READBACK')
        back=deepcopy(actual)
        for step in steps:
            a,s,p,sym=e.slot(back,step['ref'])
            check(e.triple(a)==step['new'],'PART')
            a.update(step['old'])
            for k,val in step['old'].items():
                for r in (s,p):
                    if k in r:r[k]['value']=val
            sym['value']=step['old']['Value']
        caption(back)['value']=caption(before)['value']
        for k in before:
            if k[0] in ('BOARD','SCH','SCH_PAGE','PCB'):
                meta=e.one(v for _,v in c.items(back[k],'META'))
                check(meta['title']==title,'TITLE')
                meta['title']=e.one(v for _,v in c.items(before[k],'META'))['title']
        c.restore_frame(before,back,title)
        check(back==before,'UNRELATED_DRIFT')
        counts=c.audit(dest,c.pin_map(c.bridge.pcb_of(before)))
        old_issues={(r['kind'],r['target']) for r in quality.evaluate(before)['issues']}
        check(all((r['kind'],r['target']) in old_issues for r in quality.evaluate(actual)['issues']),'TEXT_DRIFT')
        changed=e.Snapshot(dest.name,dest.read_bytes())
        impact={k:sorted({v for step in steps for v in step['impact'][k]}) for k in steps[0]['impact']}
        impact['neighbors']=sorted(set(impact['neighbors'])-{r['ref'] for r in steps})
        plan=dict(steps[0],steps=steps,command=text.strip(),impact=impact,counts=counts,
                  source=snapshot.digest,target=changed.digest,file=changed.file,
                  nativeDRC='NOT_RUN',quote='QUOTE_INCOMPLETE',unrelated='MATCH',
                  candidate=dict(kind='FILTER_BANK',footprint='UNVERIFIED',equivalence='UNVERIFIED',
                                 allowPurchase=False,verifiedSavingsCNY=None))
        return c.result('PREVIEW',plan=plan),changed
