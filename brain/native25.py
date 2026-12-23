"""Local EPRO2 inventory and bounded native typography. Never reuse arbitrary project code."""
import base64
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import core_tools as c
import quality
from providers import strict
from reentry22 import need, LIMIT


def audit(raw):
    """Inspect an untrusted non-template project without creating an editor session."""
    need(0 < len(raw) <= LIMIT, 'SIZE')
    with TemporaryDirectory() as td:
        path = Path(td)/'review.epro2'
        path.write_bytes(raw)
        with ZipFile(path) as z:
            entries = z.infolist()
            need(2 <= len(entries) <= 128 and len(z.namelist()) == len(set(z.namelist())), 'ARCHIVE')
            need(sum(x.file_size for x in entries) <= 10000000 and
                 all(x.compress_type in (0,8) and not x.flag_bits & 1 for x in entries), 'SIZE')
            need(isinstance(strict(z.read('project2.json')),dict) and z.testzip() is None, 'META')
            src, = [x for x in entries if x.filename.endswith('.epru')]
            need(z.read(src).count(b'\n') <= 60000, 'ROWS')
        docs = c.docs(path)
        board, = [v for (kind,_),v in docs.items() if kind == 'PCB']
        pages = [v for (kind,_),v in docs.items() if kind == 'SCH_PAGE']
        need(0 < len(pages) <= 64, 'PAGES')
        def label(val):
            need(isinstance(val, str) and 0 < len(val) <= 128 and val.isprintable(), 'LABEL')
            return val

        def parts(records):
            owners = {pid for pid,_ in c.items(records,'COMPONENT')}
            attrs = defaultdict(dict)
            for _,a in c.items(records,'ATTR'):
                pid, k = a.get('parentId'), a.get('key')
                if pid in owners and k in ('Designator','Value','Nominal','Supplier'):
                    need(k not in attrs[pid], 'DUP_ATTR')
                    attrs[pid][k] = a.get('value')
            return {i:a for i,a in attrs.items() if a.get('Designator')
                    and not a['Designator'].startswith('#')}

        sch = defaultdict(list)
        for page in pages:
            for a in parts(page).values():
                sch[label(a['Designator'])].append(a)
        pcb = parts(board)
        need(0 < len(pcb) <= 1000 and len(pcb) == len(c.items(board,'COMPONENT')) and sch, 'PARTS')
        refs = {i:label(a['Designator']) for i,a in pcb.items()}
        need(len(set(refs.values()))==len(pcb),'DUP_PCB_REF')
        pads = defaultdict(dict)
        nets = Counter()
        for uid, v in c.items(board,'PAD_NET'):
            kind, owner, num, _ = json.loads(uid)
            need(kind=='PAD_NET' and owner in refs and label(num) not in pads[owner], 'PAD')
            net = v.get('padNet')
            pads[owner][num] = '' if net in (None,'') else label(net)
            if net:
                nets[net] += 1
        need(0 < sum(len(g) for g in pads.values()) <= 16000, 'PAD_COUNT')
        rows = []
        for owner, ref in sorted(refs.items(), key=lambda item:item[1]):
            part = pcb[owner]
            flags = []
            if not sch.get(ref):
                flags.append('原理图缺位号')
            elif len(sch[ref])>1:
                flags.append('多单元或重复位号')
            else:
                other = sch[ref][0]
                for field in ('Value','Nominal','Supplier'):
                    if part.get(field) and other.get(field) and other[field]!=part[field]:
                        flags.append(field+' 不一致')
            if not pads[owner] or not all(pads[owner].values()):
                flags.append('有未分配网络的焊盘或缺记录')
            rows.append(dict(ref=ref,value=label(part.get('Value') or part.get('Nominal') or '—'),
                             pads=pads[owner],flags=flags))
        return c.result('INVENTORY',sha256=c.bridge.sha(path),pages=len(pages),parts=len(rows),
            layers=sum(bool(v.get('use')) and v.get('layerType') in ('TOP','BOTTOM','SIGNAL')
                       for _,v in c.items(board,'LAYER')),
            pads=sum(len(g) for g in pads.values()),nets=dict(sorted(nets.items())),rows=rows,
            missingPCB=sorted(set(sch)-set(refs.values())),readOnly=True,nativeDRC='NOT_RUN',
            allowPurchase=False,verifiedSavingsCNY=None)


def silk(d):
    return {v['value']:v for _,v in c.items(c.bridge.pcb_of(d),'ATTR') if v['key']=='Designator'}


def silk_positions(d):
    return [[key,round(v['x']*.0254,5),round(-v['y']*.0254,5),round(v['fontSize']*.0254,4)]
            for key,v in sorted(silk(d).items())]


def style(d):
    """For the four qualified layouts only. All geometry verified again after encoding."""
    channels = set()
    for _,v in c.items(c.page(d),'TEXT'):
        if v['value'][:2] in ('01','02','03','04'):
            v.update(fontSize=14,fontWeight=True)
        m = re.fullmatch(r'CH([0-7])   /   A\1',v['value'])
        if m:
            i = int(m[1])
            channels.add(i)
            v.update(value=f'CH{i}  /  A{i}    R{10+i} + C{10+i}',fontSize=11,
                     fontWeight=True,x=v['x']-46)
    need(len(channels)==8,'CHANNEL_HEADINGS')
    labels = silk(d)
    for v in labels.values():
        v['fontSize']=35.43307
    # Keep enlarged text off vias, moving only affected labels by 8 mil within their own row.
    issues = []
    quality.board_checks(d,issues)
    shifted = sorted({issue['target'] for issue in issues if issue['kind']=='SILK_VIA'})
    for ref in shifted:
        labels[ref]['y']=round(labels[ref]['y']+8,5)
    need(not quality.evaluate(d)['issues'],'READABILITY')
    return dict(positions=silk_positions(d),channelHeadings=8,silks=len(labels),shifted=shifted,fromMm=0.8,toMm=0.9)


def match_view(doc, expected):
    """Retain small manual reference moves, never accept changes to copper or hidden text."""
    styled = any(v['value']=='CH0  /  A0    R10 + C10' for _,v in c.items(c.page(doc),'TEXT'))
    if styled:
        style(expected)
    src, dst = silk(doc), silk(expected)
    need(src.keys()==dst.keys(),'REFS')
    moved = []
    for key,v in dst.items():
        x,y = src[key]['x'],src[key]['y']
        need(all(type(n) in (float,int) and math.isfinite(n) for n in (x,y)),'POSITION')
        if (x,y)!=(v['x'],v['y']):
            need(math.hypot(x-v['x'],y-v['y'])*.0254<=.35,'SILK_OFFSET')
            v.update(x=x,y=y)
            moved.append(key)
    if moved:
        need(not quality.evaluate(expected)['issues'],'SILK_COLLISION')
    return sorted(moved),styled


def process(body):
    from reentry22 import reenter
    need(set(body)=={'op','archive'} and isinstance(body['archive'],str), 'FORMAT')
    data = base64.b64decode(body['archive'],validate=True)
    if body['op']=='inventory':
        return audit(data)
    need(body['op']=='polish','MODE')
    with TemporaryDirectory() as td:
        return reenter(data,td,polish=True)
