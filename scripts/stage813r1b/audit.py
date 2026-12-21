"""Read-only replay of the actual R1a exports. Fail closed on unknown record changes."""
import json
import sys
import zipfile
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'stage813r1a'))
from diagnosis import digest, fills, g, geometry_signature
from resume import review

OLD = 'e42ddfa0903f75358516e08ab00a88447cacfb764c49140ea66a67f97c2840ae'
NEW = 'a5156015000e2aca020c10bead2f46118c5d322adc1da43a270c8a82548d417f'


def headers(path):
    pcb, fields = {}, {}
    with zipfile.ZipFile(path) as z:
        entry, = [n for n in z.namelist() if n.endswith('.epru')]
        for line in z.read(entry).decode().splitlines():
            if not line.strip():
                continue
            h,v = g.split_record(line)
            head = json.loads(h)
            if head['type']=='DOCHEAD':
                body = json.loads(v)
                key = body['docType'], body['uuid']
                fields[key] = body
            elif key[0]=='PCB':
                k = head['type'],head.get('id')
                g.check(k not in pcb, 'DUPLICATE_RECORD')
                pcb[k] = head
    return pcb,fields


def inspect(base, f):
    before, after = f/'repoured.epro2', f/'synced.epro2'
    g.check((g.sha(before), g.sha(after)) == (OLD, NEW), 'ORIGINALS_ONLY')
    replay = review(base, f, 'applied')
    g.check(replay['issues'] == ['ValueError DRIFT PCB.ATTR,PCB.COMPONENT,PCB.PAD_NET'], 'R1A_REPLAY')
    sch = f/'schematic.enet'
    refs = g.parts(sch)
    proof = base/'proof/LDO2'
    plan = g.read(proof/'routes.json')
    want = g.expected(plan['board'])
    docs = [g.native(v) for v in (before, after)]
    p, q = map(g.pcb_of, docs)
    g.check(g.board_map(docs[0]) == g.board_map(docs[1]) == want, 'PAD_NET')
    g.check(fills(before) == fills(after) and g.items(p,'POURED') == g.items(q,'POURED'), 'POURED')
    with zipfile.ZipFile(before) as a, zipfile.ZipFile(after) as b:
        g.check(a.read('project2.json') == b.read('project2.json'), 'META')
        added = sorted(set(b.namelist()) - set(a.namelist()))
    g.check(g.delta(q,refs) == [], 'UNRESOLVED')
    before_rows, after_rows = map(g.preserved, (before, after))
    counts = Counter(COMPONENT=5, ATTR=32, PAD_NET=12)
    for diff in [before_rows-after_rows, after_rows-before_rows]:
        g.check(Counter(x[1] for x in diff.elements()) == counts and
                all(x[0][0]=='PCB' for x in diff), 'OTHER_CHANGE')
    names = {v['parentId']:v['value'] for i,v in g.items(p,'ATTR') if v['key']=='Designator'}
    changes = []
    maxima = {}
    for kind in counts:
        left, right = [g.unique(g.items(x,kind)) for x in (p,q)]
        g.check(left.keys() == right.keys(), 'RECORD_ID')
        for i, v in left.items():
            w = right[i]
            if digest(v) == digest(w):
                continue
            predicted = v.copy()
            if kind == 'PAD_NET':
                ref = names[json.loads(i)[1]]
                predicted.update(attrsMap={}, partitionId='')
            else:
                ref = names[i if kind=='COMPONENT' else v['parentId']]
                g.check(v['groupId']=='' and v['partitionId'] is None, 'GROUP')
                predicted['partitionId'] = ''
                if kind == 'COMPONENT':
                    predicted['groupId'] = 0
                    if v['zIndex'] == 0:
                        predicted['zIndex'] = -1
                    predicted['attrs'] = dict(v['attrs'])
                    predicted['attrs'][g.CHANNEL] = refs[ref][g.CHANNEL]
                    label = json.loads(w['attrs']['DeviceName'], object_pairs_hook=g.unique)
                    g.check(label==dict(name=refs[ref]['Name'], source='', uuid=refs[ref]['Device']), 'DEVICE')
                    predicted['attrs']['DeviceName'] = w['attrs']['DeviceName']
                    predicted['pinSwapInfo'] = {i+pad:dict(pinClass='', differentialPairClass='')
                        for code,_ in g.items(p,'PAD_NET') for _,parent,num,pad in [json.loads(code)] if parent==i}
                    g.check(v['pinSwap'] is False, 'SWAP')
                else:
                    del predicted['groupId']
                    predicted.update(groupID=0, bold=0, italic=0)
                    if v['key'] in ('Name','Footprint','Designator'):
                        predicted['zIndex'] = 1 if v['key']=='Designator' else -1
                for key in ('x','y','strokeWidth'):
                    if key in v and v[key]!=w[key]:
                        prev = Decimal(str(v[key]))
                        new = prev.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
                        predicted[key] = float(new)
                        k = kind+'.'+key
                        maxima[k] = max(maxima.get(k,0),float(abs(new-prev)))
            g.check(digest(predicted)==digest(w), 'UNEXPLAINED '+kind+' '+i)
            fields = {k:[v.get(k,'<absent>'),w.get(k,'<absent>')] for k in sorted(set(v)|set(w))
                      if k not in v or k not in w or digest(v[k])!=digest(w[k])}
            changes.append(dict(kind=kind,id=i,ref=ref,key=v.get('key'),fields=fields))
    g.check(Counter(x['kind'] for x in changes)==counts, 'CHANGE_COUNT')
    (h1,m1),(h2,m2) = map(headers,(before,after))
    g.check(h1.keys()==h2.keys() and m1.keys()==m2.keys(), 'HEADER_IDS')
    for k in m1:
        changed = {v for v in m1[k].keys()|m2[k].keys() if m1[k].get(v)!=m2[k].get(v)}
        g.check(changed==({'user','version','updateTime'} if k[0]=='PCB' else set()), 'DOCUMENT_META')
    ids = {(item['kind'],item['id']) for item in changes}
    g.check({i for i in h1 if h1[i]!=h2[i]}==ids,'HEADER_SCOPE')
    for i in ids:
        g.check(h2[i]==dict(h1[i],firstTicket=h1[i]['ticket'],ticket=h2[i]['ticket']), 'TICKET_LINK')
    lock = dict(records=geometry_signature(after),channels=replay['original']['sourceChannels'],
                projectHash=g.fingerprint(sch),partsHash=digest(refs),fills=fills(after),
                approvedExport=NEW,release=False)
    return dict(lock=lock, originalStatus='BLOCKED', acceptanceDRC='NOT_RUN', release=False,
                baselineChecks='UNKNOWN',directImport='CHANNEL_MISSING', addedMembers=added,
                matchedFirstTickets=len(ids),records=sum(before_rows.values()),changed=counts, unchanged=sum(before_rows.values())-len(changes),
                geometry=g.geometry(docs[1],plan,refs,filled=True), pads=want,
                channels=g.facts(docs[1]),maxAxisOrStrokeDeltaMil=maxima,details=changes)


if __name__ == '__main__':
    print(json.dumps(inspect(*map(Path,sys.argv[1:])),ensure_ascii=False,indent=2))
