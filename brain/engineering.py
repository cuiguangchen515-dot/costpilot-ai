"""S9.5 reads the actual native archive. Only server-generated, unpoured snapshots enter here."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import math
import re
import tempfile

import core_tools as core
from core_tools import items, unique, check

# References to real records in the locked S7 templates, never model-generated part IDs.
SLOTS = {('RC','R1'): [('RC','R1'), ('TIMER','R2')],
         ('RC','C1'): [('RC','C1'), ('TIMER','C2')],
         ('LED','R1'): [('LED','R1'), ('RC','R1')]}
VALUES = {'10k':10000, '68k':68000, '270':270, '15n':15e-9, '10n':10e-9}
KEYS = ('Value','Nominal','Supplier')
# Catalog-only proposal. Physical layout, supply and electrical equivalence are unverified.
# https://www.lcsc.com/product-detail/C2170129.html
C5_MPN = 'C0603C153K1RACTU'
C5_CODE = 'C2170129'


def c5_part():
    return dict(Value=C5_MPN, Nominal='15n', Supplier=C5_CODE)


@dataclass(frozen=True)
class Snapshot:
    file: str
    data: bytes

    @property
    def digest(self):
        return hashlib.sha256(self.data).hexdigest()

    def write(self, folder):
        path = Path(folder)/self.file
        with path.open('xb') as f:
            f.write(self.data)
        return path


def one(values):
    value, = values
    return value


def graph(doc):
    board = core.bridge.pcb_of(doc)
    raw = core.pin_map(board)
    nets = {n:dict(pins=[],tracks=[],vias=[],pours=[]) for n in sorted(set(raw.values()))}
    parts = {}
    for r,(comp,a) in sorted(core.attrs(board).items()):
        parts[r] = dict(channel=comp['attrs']['Channel ID'], footprint=a['Footprint'],
                        nominal=a.get('Nominal'), supplier=a.get('Supplier'), pins={})
    for pin,net in sorted(raw.items()):
        ref,num = pin.rsplit('.',1)
        parts[ref]['pins'][num] = net
        nets[net]['pins'].append(pin)
    for kind,field in [('LINE','tracks'),('VIA','vias'),('POUR','pours')]:
        for uid,v in items(board,kind):
            net = v.get('netName')
            if net:
                nets[net][field].append(uid)
    return dict(parts=parts,nets=nets)


def impact(g,ref):
    keys = sorted(set(g['parts'][ref]['pins'].values()))
    groups = [g['nets'][n] for n in keys]
    refs = {pin.rsplit('.',1)[0] for n in groups for pin in n['pins']}
    return dict(nets=keys,neighbors=sorted(refs-{ref}),
                **{k:[uid for n in groups for uid in n[k]] for k in ('tracks','vias','pours')})


def fields(rows, ref):
    parent = one(x['parentId'] for _,x in items(rows,'ATTR')
                 if x.get('key')=='Designator' and x.get('value')==ref)
    return unique((x['key'],x) for _,x in items(rows,'ATTR') if x.get('parentId')==parent)


def slot(doc,ref):
    pc = core.bridge.pcb_of(doc)
    sch = core.page(doc)
    p,s = fields(pc,ref),fields(sch,ref)
    uid = p['Device']['value']
    check(s['Device']['value']==uid, 'DEVICE_LINK')
    for rows in (pc,sch):
        check(sum(x.get('key')=='Device' and x.get('value')==uid for _,x in items(rows,'ATTR'))==1,
              'SHARED_DEVICE')
    a = one(v for _,v in items(doc['DEVICE',uid],'META'))['attributes']
    check(a['Symbol']==s['Symbol']['value'] and a['Footprint']==p['Footprint']['value'],'LIB_LINK')
    check(sum(x.get('key')=='Symbol' and x.get('value')==a['Symbol'] for _,x in items(sch,'ATTR'))==1,
          'SHARED_SYMBOL')
    sym = one(v for _,v in items(doc['SYMBOL',a['Symbol']],'ATTR') if v.get('key')=='Value')
    check(sym['value']==a['Value'],'SYMBOL_VALUE')
    for row in (p,s):
        for k in KEYS:
            if k=='Value' and row is p and k not in row:
                continue
            check(row[k]['value']==a[k], 'ATTRIBUTE_'+k)
    return a,s,p,sym


def footprint(doc,a):
    pads = items(doc['FOOTPRINT',a['Footprint']],'PAD')
    check(len(pads)==2 and {v['num'] for _,v in pads}=={'1','2'}, 'PAD_COUNT')
    return (a['Origin Footprint'], sorted(tuple(json.dumps(v.get(k),sort_keys=True) for k in
            ('num','layerId','centerX','centerY','defaultPad','angle','hole')) for _,v in pads))


def triple(a):
    return {k:a[k] for k in KEYS}


def choices(doc,family,ref):
    a = slot(doc,ref)[0]
    manifest = json.loads((core.HERE/'templates/source.json').read_bytes())
    options = []
    for name,source in SLOTS[family,ref]:
        f = core.HERE/'templates'/('CP73_'+name+'_NATIVE.epro2')
        check(core.bridge.sha(f)==manifest[name]['sha256'], 'TEMPLATE_MISMATCH')
        lib = core.docs(f)
        part = slot(lib,source)[0]
        check(footprint(doc,a)==footprint(lib,part), 'FOOTPRINT_MISMATCH')
        options.append(triple(part))
    if (family,ref)==('RC','C1'):
        import rc_sheet
        if rc_sheet.active(doc):
            rc_sheet.audit(doc)
            options.append(c5_part())
    check(triple(a) in options,'PART_OUTSIDE_CATALOG')
    return options


def metric(doc,family):
    def value(r):
        return VALUES[slot(doc,r)[0]['Nominal']]
    if family=='RC':
        return dict(label='理想截止频率',unit='Hz',value=round(1/(2*math.pi*value('R1')*value('C1')),3))
    if family=='LED':
        return dict(label='按 3.3 V、压降 2 V 估算电流',unit='mA',value=round(1300/value('R1'),3))


def inspect(doc,family):
    g = graph(doc)
    g['options'] = {r:choices(doc,family,r) for n,r in SLOTS if n==family}
    g['metric'] = metric(doc,family)
    if family in ('ADC','NODE'):
        from channels14 import filters
        g['filters']=filters(doc)
    import rc_sheet
    if rc_sheet.active(doc):
        g['schematic']=rc_sheet.preview(doc)
    return g


def parse(text,options):
    """A full sentence must name exactly one reference and one explicit value or MPN."""
    if not isinstance(text,str) or len(text)>96:
        return core.unsupported('BAD_EDIT')
    if re.search('删除|去掉|移除|取消|短接|旁路',text):
        return core.unsupported('禁止删除或旁路器件，可能破坏限流、保护或网络连接。')
    match = re.fullmatch(r'(?:请)?(?:把|将)?\s*([a-zA-Z]+[0-9]+)\s*(?:的)?(?:阻值|容值|型号)?\s*'
                         r'(?:(?:改成|改为|换成|替换为|换为|设为|=)\s*(.*?))?[。！]?',text.strip())
    if not match:
        return core.unsupported('仅支持单个位号和一个明确的值或型号。')
    ref,raw = match.groups()
    ref = ref.upper()
    if ref not in options:
        return core.unsupported('该位号未开放替换，不能删除器件或移动接口。')
    if not raw:
        return core.result('NEEDS_INPUT',question='请明确 '+ref+' 的目标值和单位，或填写候选型号。')
    for item in options[ref]:
        if raw.upper()==item['Value'].upper():
            return ref,item
    # Do not fold case across SI prefixes (M, m, k, n).
    val = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)\s*([kK](?:Ω|欧姆|欧|ohm)?|Ω|欧姆|欧|ohm|n[Ff]|纳法)',raw)
    if not val:
        if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',raw):
            return core.result('NEEDS_INPUT',question='请给出单位，例如 kΩ、Ω 或 nF。')
        return core.unsupported('未识别的目标值或型号。请使用列表中的候选。')
    unit = val[2]
    if (unit in ('nF','nf','纳法'))!=ref.startswith('C'):
        return core.unsupported('单位与位号类型不一致。')
    from decimal import Decimal, localcontext
    with localcontext() as ctx:
        ctx.prec = 110
        value = Decimal(val[1]) * (1000 if unit.startswith(("K","k")) else 1)
    hits=[]
    for item in options[ref]:
        label = item['Nominal']
        expected = int(label.rstrip('kn')) * (1000 if label.endswith('k') else 1)
        if value==expected:
            hits.append(item)
    if len(hits)>1:
        return core.result('NEEDS_INPUT',question='多个型号具有相同标称值，请指定完整型号。可选 '+ '、'.join(x['Value'] for x in hits))
    if hits:
        return ref,hits[0]
    return core.unsupported('该值未在同封装候选中，未进行近似替换。')


def amend(doc,ref,new,title):
    a,s,p,sym = slot(doc,ref)
    a.update(new)
    sym['value'] = new['Value']
    for row in (s,p):
        for k,v in new.items():
            if k in row:
                row[k]['value'] = v
    for (kind,_),rows in doc.items():
        if kind in ('BOARD','SCH','SCH_PAGE','PCB'):
            one(x for _,x in items(rows,'META'))['title'] = title
    import rc_sheet
    if rc_sheet.active(doc):
        rc_sheet.stamp(doc,title)
    else:
        core.sync_new_frame(doc,title)


def verify_edit(before,after,family,ref,new,title):
    """Independent reverse comparison: restore only the approved attribute locations."""
    import copy
    check(new in choices(before,family,ref),'CANDIDATE')
    a,s,p,sym = slot(before,ref)
    old = triple(a)
    check(old!=new,'NO_CHANGE')
    back = copy.deepcopy(after)
    import rc_sheet
    is_c3=rc_sheet.active(before)
    if is_c3:
        rc_sheet.audit(after)
    current,sch,pcb,symbol = slot(back,ref)
    check(triple(current)==new,'PART_MISMATCH')
    current.update(old)
    symbol['value'] = sym['value']
    for orig,now in ((s,sch),(p,pcb)):
        for key in KEYS:
            if key in orig:
                now[key]['value'] = orig[key]['value']
    for k in before:
        if k[0] in ('BOARD','SCH','SCH_PAGE','PCB'):
            meta = one(x for _,x in items(back[k],'META'))
            check(meta['title']==title, 'TITLE')
            meta['title'] = one(x for _,x in items(before[k],'META'))['title']
    if is_c3:
        rc_sheet.stamp(back,one(v['title'] for _,v in items(core.page(before),'META')))
    else:
        core.restore_frame(before,back,title)
    check(back==before,'UNRELATED_DRIFT')


def build(snapshot,family,text,title):
    if not isinstance(text,str) or len(text)>96:
        return core.unsupported('BAD_EDIT'),None
    if family in ('ADC','NODE'):
        from channels14 import build_filters
        return build_filters(snapshot,family,text,'CP14_'+family+'_'+title[-12:])
    commands=re.split(r'\s*(?:[，,；;]\s*(?:同时|并且|并)?|同时|并且)\s*',text)
    if len(commands)==1:
        return single(snapshot,family,text,title)
    if family!='RC' or len(commands)!=2 or not all(commands):
        return core.unsupported('组合修改仅支持 RC 的 R1 和 C1，各一次。'),None
    # Intermediate bytes are local and never published to the version stack.
    current=snapshot
    steps=[]
    for index,command in enumerate(commands):
        reply,current=single(current,family,command,'CP11_RC_'+title[-12:] if index else 'CP11_TMP_'+title[-10:])
        if not current:
            return reply,None
        steps.append(reply['plan'])
    if {x['ref'] for x in steps}!={'R1','C1'}:
        return core.unsupported('组合修改中位号不能重复。'),None
    impact={k:sorted(set(steps[0]['impact'][k])|set(steps[1]['impact'][k])) for k in steps[0]['impact']}
    impact['neighbors']=sorted(set(impact['neighbors'])-{'R1','C1'})
    plan=dict(steps[0],steps=steps,command=text.strip(),impact=impact,after=steps[-1]['after'],
              target=current.digest,file=current.file,counts=steps[-1]['counts'])
    if 'candidate' in steps[1]:
        plan['candidate']=steps[1]['candidate']
    return core.result('PREVIEW',plan=plan),current


def single(snapshot,family,text,title):
    with tempfile.TemporaryDirectory() as folder:
        f = snapshot.write(folder)
        d = core.docs(f)
        g = inspect(d,family)
        parsed = parse(text,g['options'])
        if isinstance(parsed,dict):
            return parsed,None
        ref,new = parsed
        old = triple(slot(d,ref)[0])
        if old==new:
            return core.unsupported('当前器件已经是该型号。'),None
        prev = core.docs(f)
        want = core.pin_map(core.bridge.pcb_of(prev))
        if family=='RC' and ref=='C1' and new==c5_part() and title.startswith('CP95_RC_'):
            title='CP99_C5_RC_'+title[len('CP95_RC_'):]
        target = f.with_name(title+'.epro2')
        amend(d,ref,new,title)
        core.bridge.encode(f,d,target)
        actual = core.docs(target)
        verify_edit(prev,actual,family,ref,new,title)
        counts = core.audit(target,want)
        changed = Snapshot(target.name,target.read_bytes())
        plan = dict(ref=ref,command=text.strip(),old=old,new=new,impact=impact(g,ref),
                    before=g['metric'],after=metric(actual,family),counts=counts,
                    source=snapshot.digest,target=changed.digest,file=changed.file,
                    nativeDRC='NOT_RUN',quote='QUOTE_INCOMPLETE',unrelated='MATCH')
        if family=='RC' and ref=='C1' and new==c5_part():
            plan['candidate']=dict(kind='CATALOG_ONLY',footprint='UNVERIFIED',equivalence='UNVERIFIED',
                                   supply='UNVERIFIED',allowPurchase=False,verifiedSavingsCNY=None)
        return core.result('PREVIEW',plan=plan),changed
