"""Compare S87 inputs to R1 current exports without inventing a pre-pour snapshot."""
import json
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'stage87r1'))
from current import CASES, MATCH, batch, check, read, sha, docs, attrs, pcb_of, unique
from check87 import items, refs, page, children, verify87
from extract import split_record


def records(path):
    # Keep multiplicity, including records with null, empty or absent bodies.
    rows = Counter()
    documents = set()
    tag = None
    with ZipFile(path) as z:
        one, = [x for x in z.infolist() if x.filename.endswith('.epru')]
        check(one.file_size < 16_000_000, 'EPRU_SIZE')
        for line in z.read(one).decode().splitlines():
            if not line.strip():
                continue
            head, body = split_record(line)
            h = json.loads(head, object_pairs_hook=unique)
            v = json.loads(body, object_pairs_hook=unique) if body else None
            if h['type'] == 'DOCHEAD':
                tag = v['docType'], v['uuid']
                check(tag not in documents, 'DUPLICATE_DOCUMENT')
                documents.add(tag)
            else:
                check(tag is not None, 'ROW_BEFORE_HEADER')
                rows[tag, h['type'], h.get('id'), bool(body), json.dumps(v, sort_keys=True, allow_nan=False)] += 1
    return documents, rows


def compare_records(source, current, fills):
    old, a = records(source)
    new, b = records(current)
    check(old == new, 'DOCUMENT_SET')
    check(not a-b, 'DELETED_OR_CHANGED_RECORD')
    extra = b-a
    check(sum(extra.values()) == fills and all(k[0][0]=='PCB' and k[1]=='POURED' for k in extra),
          'UNEXPECTED_ADDITION')
    return dict(documentCount=len(old), preserved=sum(a.values()), addedPoured=fills)


def audit_links(doc):
    ids = {}
    meta = {}
    for kind in ('BOARD', 'SCH', 'SCH_PAGE', 'PCB'):
        (uid, rows), = [(uid, rows) for (k, uid), rows in doc.items() if k == kind]
        ids[kind] = uid
        (_, meta[kind]), = items(rows, 'META')
    check(meta['PCB']['board'] == meta['SCH']['board'] == ids['BOARD'] and
          meta['SCH_PAGE']['schematic'] == ids['SCH'], 'OWNER')
    s = page(doc)
    p = pcb_of(doc)
    sch = unique((r, children(s, i)) for i, r in refs(s).items() if r)
    pcb = attrs(p)
    check(set(sch) == set(pcb), 'REFS')
    pads = {}
    for r, (component, fields) in pcb.items():
        a = sch[r]
        check(a['Unique ID'] == component['attrs']['Unique ID'] and a['Device'] == fields['Device'], 'SOURCE '+r)
        (_, device), = items(doc['DEVICE', a['Device']], 'META')
        d = device['attributes']
        check(d['Symbol'] == a['Symbol'] and d['Footprint'] == fields['Footprint'], 'DEVICE_LINK '+r)
        pads[r] = unique((v['num'], uid) for uid, v in items(doc['FOOTPRINT', d['Footprint']], 'PAD'))
    names = refs(p)
    for key, q in items(p, 'PAD_NET'):
        kind, owner, number, uid = json.loads(key)
        check(kind == 'PAD_NET' and pads[names[owner]].pop(number) == uid, 'PAD_PRIMITIVE_ID')
    check(not any(pads.values()), 'UNREFERENCED_PAD')
    return dict(components=len(pcb), padPrimitiveLinks=len(items(p, 'PAD_NET')))


def review(original, kit, ret):
    out = batch(kit, ret, CASES)
    check(json.dumps(out, indent=2).encode()+b'\n' == (ret/'check.json').read_bytes() and
          (ret/'check.err').read_bytes() == b'', 'R1_REPLAY')
    result = {}
    for name, r in out['groups'].items():
        verify87(original, name)
        a = original/'projects'/('CP87_'+name+'.epro2')
        b = ret/name/'current.epro2'
        check(r['sheet']['pinNet']=='MATCH' and r['board']['pins']==r['sheet']['wireCount'], 'PIN_NET')
        if name == 'ADC6':
            check(r['issues'] == ['source ValueError MISSING_OR_LINK schematic.enet',
                                  'bom ValueError MISSING_OR_LINK bom.xlsx'] and
                  r['decision']=='BLOCKED' and r['crossCheck']=='NOT_RUN', 'REVIEW_ADC6')
        else:
            check(r['decision']==MATCH and not r['issues'], 'R1_CHANGED')
        result[name] = dict(projectHash=sha(b), delta=compare_records(a,b,r['board']['fills']),
                            links=audit_links(docs(b)), geometry=r['board'], crossCheck=r['crossCheck'],
                            decision=r['decision'], issues=r['issues'])
    return dict(groups=result, historicalGate='BLOCKED', nativeDRC='UNKNOWN', release=False)


if __name__ == '__main__':
    print(json.dumps(review(*map(Path, sys.argv[1:])), indent=2))
