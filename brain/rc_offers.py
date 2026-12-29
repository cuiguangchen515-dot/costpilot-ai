"""S9.9 C4: inspect frozen RC designs and compare two documented offers.
Only local data. Never changes an EDA project or asserts functional equivalence.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import tempfile
import shutil
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path
import engineering as eng

C3A = 'cbe85b06026e87a52ad7e05b753837fd6d55d1858895cadad7b25d19a97e127c'
C5 = '6f2be707b1e1681534c6481fd70e0e92cdae8f9f40e2f2c90273929aa2ada4d0'
DESIGNS = {
    C5:'c5',
    C3A:'c3a',
    'd32c81687cada6d7e9090372c9ec6d1da9b7696b964fb5345a5e91e7eacf8199':'original',
    '20d6209532dbbb8c59eb26c447241cb2cd43751e6fe90e37a8b09f947b7d9d30':'edited'
}
FIXED = 'sha256 design qty_boards refs required_qty nominal model design_supplier_id channel'.split()
INPUT = ('confirmed_mpn supplier_code mapping_evidence seller quote_date valid_to evidence '
         'unit_CNY price_break_qty MOQ pack_multiple extra_CNY tax_basis').split()
FIELDS = FIXED + INPUT


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def inspect(path):
    require(path.is_file() and path.stat().st_size < 100000, 'PROJECT_SIZE')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    require(digest in DESIGNS, 'UNREVIEWED_ARCHIVE')
    doc = eng.core.docs(path)
    if digest in (C3A,C5):
        import rc_sheet
        rc_sheet.audit(doc)
    board = eng.core.bridge.pcb_of(doc)
    require(set(eng.core.attrs(board)) == {'J1','J2','R1','C1'}, 'BOM_REFS')
    j1, j2, r, c = [eng.slot(doc, ref)[0] for ref in ('J1','J2','R1','C1')]
    require(eng.triple(j1) == eng.triple(j2) and j1['Footprint'] == j2['Footprint'], 'CONNECTOR_DRIFT')
    fp = doc['FOOTPRINT',j1['Footprint']]
    mm = lambda mil: round(mil * 0.0254, 4)
    pads = [dict(pin=p['num'], x=mm(p['centerX']), y=mm(p['centerY']),
                 width=mm(p['defaultPad']['width']), height=mm(p['defaultPad']['height']),
                 angle=p['padAngle'], layer=p['layerId']) for _,p in eng.items(fp,'PAD')]
    items = []
    for refs, part in [('J1 J2',j1),('R1',r),('C1',c)]:
        for channel in 'AB':
            items.append(dict(sha256=digest, design=DESIGNS[digest], qty_boards='3', refs=refs,
                required_qty=str(3 * len(refs.split())), nominal=part['Nominal'], model=part['Value'],
                design_supplier_id=part['Supplier'], channel=channel))
    if digest==C5:
        require(eng.triple(c)==eng.c5_part(),'C5_CAPACITOR')
    return dict(sha256=digest, design=DESIGNS[digest], rows=items, connectorPadsMm=pads,
        nativeChannels={ref:pair[0]['attrs']['Channel ID'] for ref,pair in eng.core.attrs(board).items()},
        verifiedSavingsCNY=None, scope='MATERIALS_ONLY_EXCLUDES_SHIPPING_PCB_ASSEMBLY',
        unboundRefs=[ref for a in items if a['channel']=='A' and a['design_supplier_id']=='UNBOUND'
                     for ref in a['refs'].split()], idealHz=eng.metric(doc,'RC')['value'],
        targetHz=1060, nativeBinding='UNRESOLVED', priceValidity='UNVERIFIED',
        allowPurchase=False, optimizationEligible=False, release=False)


def template(report):
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf,fieldnames=FIELDS)
    writer.writeheader()
    for r in report['rows']:
        known = r['design_supplier_id'] != 'UNBOUND'
        writer.writerow(dict(r,confirmed_mpn=r['model'] if known else '',
                              supplier_code=r['design_supplier_id'] if known else ''))
    return buf.getvalue().encode('utf-8-sig')


def number(s):
    require(re.fullmatch(r'[1-9][0-9]{0,4}', s), 'INVALID_QUANTITY')
    return int(s)


def money(s):
    require(re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,4})?',s), 'INVALID_CNY')
    return Decimal(s)


def day(s):
    value = date.fromisoformat(s)
    require(value.isoformat() == s, 'DATE_FORMAT')
    return value


def verify_files(folder, digests):
    # Read only named digest files in a dedicated local folder. Never send them anywhere.
    require(folder.is_dir() and not folder.is_symlink(), 'EVIDENCE_DIRECTORY')
    for digest in digests:
        path = folder / digest
        require(path.is_file() and not path.is_symlink() and
                path.resolve().parent == folder.resolve() and
                0 < path.stat().st_size <= 25_000_000, 'EVIDENCE_FILE')
        with path.open('rb') as source:
            require(hashlib.file_digest(source, 'sha256').hexdigest()==digest,'EVIDENCE_CHANGED')


def compare(report, blob, today, folder):
    require(len(blob) <= 65536, 'CSV_SIZE')
    reader = csv.DictReader(io.StringIO(blob.decode('utf-8-sig'), newline=''))
    require(reader.fieldnames == FIELDS, 'CSV_HEADER')
    expected = {(x['channel'],x['refs']):x for x in report['rows']}
    sellers, parts, totals, lines = {}, {}, {'A':Decimal(0),'B':Decimal(0)}, []
    evidence = {'A':set(), 'B':set()}
    mappings = set()
    reviewed=None
    if report.get('sha256') in (C3A,C5):
        import rc_market
        reviewed=rc_market.snapshot()
    for row in reader:
        require(set(row) == set(FIELDS) and all(v and v.strip()==v and v.isprintable()
                for v in row.values()), 'MISSING_OR_INVALID_FIELDS')
        ch, refs = row['channel'],row['refs']
        key = ch, refs
        require(key in expected, 'UNEXPECTED_OR_DUPLICATE_ROW')
        require({k:row[k] for k in FIXED} == expected.pop(key), 'PROJECT_OR_BOM_DRIFT')
        supplier, mpn = row['supplier_code'],row['confirmed_mpn']
        require(re.fullmatch(r'C[1-9][0-9]{0,11}',supplier), 'INVALID_PART_CODE')
        if row['design_supplier_id']!='UNBOUND':
            require((supplier,mpn)==(row['design_supplier_id'],row['model']), 'PART_MISMATCH')
        else:
            require(mpn not in (row['model'],'UNBOUND'),
                    'UNRESOLVED_FOOTPRINT')
        require(parts.setdefault(refs,(supplier,mpn)) == (supplier,mpn), 'CHANNEL_BOM_MISMATCH')
        require(day(row['quote_date'])==today<=day(row['valid_to']), 'NOT_SAME_DAY_OR_EXPIRED')
        require(row['tax_basis']=='CNY_TAX_INCLUDED', 'TAX_SCOPE')
        require(sellers.setdefault(ch,row['seller'].casefold())==row['seller'].casefold(), 'MIXED_SELLERS')
        for field in ('evidence','mapping_evidence'):
            require(re.fullmatch(r'[0-9a-f]{64}',row[field]) and len(set(row[field]))>1,'EVIDENCE_HASH')
        if reviewed:
            rc_market.check_prior_evidence(row,reviewed)
        mappings.add(row['mapping_evidence'])
        evidence[ch].add(row['evidence'])
        unit, fee = money(row['unit_CNY']),money(row['extra_CNY'])
        require(unit>0, 'NONPOSITIVE_PRICE')
        pack = number(row['pack_multiple'])
        need = max(number(row['required_qty']),number(row['MOQ']))
        buy = ((need + pack - 1)//pack)*pack
        require(number(row['price_break_qty'])<=buy, 'INELIGIBLE_PRICE_BREAK')
        amount = buy*unit+fee
        totals[ch] += amount
        lines.append(dict(channel=ch,refs=refs,buy=buy,mpn=mpn,supplier=supplier,
                          amountCNY=format(amount,'.4f')))
    require(not expected, 'INCOMPLETE_PAIR')
    require(len(set(sellers.values()))==2, 'SAME_SELLER')
    require(len({p[0] for p in parts.values()})==3, 'PART_ALIAS')
    require(evidence['A'].isdisjoint(evidence['B']), 'REUSED_QUOTE_EVIDENCE')
    verify_files(folder, mappings | evidence['A'] | evidence['B'])
    return dict(report, status='SCENARIO_ONLY_PENDING_MAPPING_AND_EVIDENCE_REVIEW',
        ledgerSha256=hashlib.sha256(blob).hexdigest(), date=today.isoformat(), lines=lines,
        aCNY=format(totals['A'],'.4f'), bCNY=format(totals['B'],'.4f'),
        bMinusACNY=format(totals['B']-totals['A'],'.4f'), verifiedSavingsCNY=None)


def collect(report, ledger, today, output):
    """Convert local filenames to digest-addressed evidence and run the strict comparison."""
    require(report['sha256'] in (C3A,C5), 'FROZEN_RC_ONLY')
    require(not ledger.is_symlink() and ledger.is_file() and ledger.stat().st_size<=65536,'CSV_SIZE')
    raw=ledger.read_bytes()
    source=ledger.parent/'proof'
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    require(reader.fieldnames==FIELDS,'CSV_HEADER')
    rows=list(reader)
    require(len(rows)==len(report['rows']),'ROW_COUNT')
    missing=[]
    for i,row in enumerate(rows,2):
        require(set(row)==set(FIELDS),'CSV_SHAPE')
        for key in INPUT:
            if not (row[key] or '').strip():
                missing.append([i,key])
    if missing:
        return dict(status='BLOCKED', reason='MISSING_FIELDS', missing=missing,
                    release=False, verifiedSavingsCNY=None, optimizationEligible=False,allowPurchase=False)
    require(source.is_dir() and not source.is_symlink() and
            source.resolve().parent==ledger.parent.resolve(),'PROOF_FOLDER')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        seen={}
        for row in rows:
            for field in ('mapping_evidence','evidence'):
                name=row[field]
                require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,75}\.(pdf|png|jpg|jpeg|webp)',name,re.I)
                        and not Path(name).is_reserved(),'PROOF_NAME')
                if name not in seen:
                    path=source/name
                    require(not path.is_symlink() and path.is_file() and path.resolve().parent==source.resolve()
                            and 0<path.stat().st_size<=25_000_000,'PROOF_FILE')
                    with path.open('rb') as handle:
                        digest=hashlib.file_digest(handle,'sha256').hexdigest()
                    if not (folder/digest).exists():
                        shutil.copyfile(path,folder/digest)
                    seen[name]=digest
                row[field]=seen[name]
        buf=io.StringIO(newline='')
        writer=csv.DictWriter(buf,fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
        blob=buf.getvalue().encode('utf-8-sig')
        result=compare(report,blob,today,folder)
        result.update(inputSha256=hashlib.sha256(raw).hexdigest(),proofIndex=seen)
        with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('offers.csv',blob)
            archive.writestr('review.json',json.dumps(result,ensure_ascii=False,indent=2))
            for digest in sorted(set(seen.values())):
                archive.write(folder/digest,'evidence/'+digest)
        return result


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('project',type=Path)
    opts = cli.add_mutually_exclusive_group()
    opts.add_argument('--template',type=Path)
    opts.add_argument('--compare',type=Path)
    opts.add_argument('--collect',type=Path,help='C3A or C5 ledger using local proof filenames')
    opts.add_argument('--screen',type=Path,help='proof folder of the archived C4 observation')
    cli.add_argument('--boards',type=int,help='quantity for the observation only')
    args = cli.parse_args()
    try:
        result = inspect(args.project)
        if args.screen:
            import rc_market
            result=rc_market.screen(result,args.screen,3 if args.boards is None else args.boards)
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 2
        require(args.boards is None,'BOARDS_ONLY_FOR_SCREEN')
        if args.template:
            with args.template.open('xb') as out:
                out.write(template(result))
        if args.collect:
            result=collect(result,args.collect,date.today(),args.collect.with_suffix('.review.zip'))
            if result['status']=='BLOCKED':
                print(json.dumps(result,ensure_ascii=False))
                return 2
        if args.compare:
            with args.compare.open('rb') as f:
                result = compare(result,f.read(65537),date.today(),args.compare.parent/'evidence')
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError, OSError, csv.Error) as exc:
        print(json.dumps(dict(status='BLOCKED',reason=str(exc)[:100],release=False,
                              verifiedSavingsCNY=None)))
        return 2
    return 0


if __name__=='__main__':
    raise SystemExit(main())
