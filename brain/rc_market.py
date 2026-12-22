"""C4.1. Replay the reviewed observations, without turning a listing into a valid offer."""
import hashlib
import json
from decimal import Decimal
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def snapshot():
    # No external price book or spreadsheet may overwrite the reviewed facts.
    raw=Path(__file__).with_name('c4_review.json').read_bytes().replace(b'\r\n',b'\n')
    require(hashlib.sha256(raw).hexdigest()=='ccbebb72386ecc554bf920c1f14c5558e1756f7ce130b8b349e1f9e93c2239e2',
            'REVIEW_CHANGED')
    return json.loads(raw)


def check_prior_evidence(row, review):
    # These exact files have no tax confirmation. New independent evidence is unaffected.
    if row['evidence'] in review['proof'].values():
        if row['evidence']==review['proof']['A_C1.pdf']:
            raise ValueError('REFERENCE_ONLY_OUT_OF_STOCK')
        raise ValueError('NOT_A_TAX_CONFIRMED_QUOTE')
    candidate=next(x for x in review['observations'] if x['refs']=='J1 J2')
    if row['refs']=='J1 J2':
        require(row['supplier_code']!=candidate['code'] and
                row['confirmed_mpn'].casefold()!=candidate['mpn'].casefold() and
                row['mapping_evidence']!=review['proof']['mapJ.pdf'],'C3A_CONNECTOR_LAYOUT_CONFLICT')


def dimensions(pads, drawing):
    # Align the row axis. Compare only absolute dimensions; pin 1 is not inferred.
    a,b=sorted(pads,key=lambda pad:pad['pin'])
    require(a['pin']=='1' and b['pin']=='2' and all(
        p['angle']==0 and p['layer']==1 and p['width']==a['width'] and p['height']==a['height']
        for p in (a,b)), 'UNSUPPORTED_PAD_LAYOUT')
    dx,dy=abs(a['x']-b['x']),abs(a['y']-b['y'])
    design=dict(pitch=dy,longSide=a['width'],shortSide=a['height'],
                transverseCenters=dx,transverseSpan=round(dx+a['width'],4))
    target=dict(pitch=drawing['pitchMm'],longSide=drawing['padLongMm'],shortSide=drawing['padShortMm'],
                transverseCenters=round(drawing['spanMm']-drawing['padLongMm'],4),transverseSpan=drawing['spanMm'])
    delta={k:round(design[k]-target[k],4) for k in design}
    return dict(designMm=design,drawingMm=target,designMinusDrawingMm=delta,
                dimensionMatch=not any(delta.values()),pinOrder='UNVERIFIED')


def line(item, board_count, fixed, shape):
    required=board_count*len(item['refs'].split())
    pack=item['multiple']
    qty=((max(required,item['minimum'])+pack-1)//pack)*pack
    reasons=[]
    if item['refs']=='J1 J2':
        reasons.extend(['UNBOUND','PIN_ORDER_UNVERIFIED'])
        if not shape['dimensionMatch']:
            reasons.append('LAND_PATTERN_DIFF')
    elif (item['mpn'],item['code'])!=(fixed['model'],fixed['design_supplier_id']):
        reasons.append('PART_MISMATCH')
    if item['priceKind']!='DISPLAY':
        reasons.append('REFERENCE_ONLY')
    if item['stock']<qty:
        reasons.append('OUT_OF_STOCK' if not item['stock'] else 'INSUFFICIENT_STOCK')
    unit=next((u for threshold,u in reversed(item['tiers']) if threshold<=qty),None)
    if unit is None:
        reasons.append('MISSING_TIER')
    subtotal=None if reasons else format(Decimal(unit)*qty,'.4f')
    return dict(refs=item['refs'],required=required,roundedQty=qty,excess=qty-required,
                stock=item['stock'],displayUnitCNY=unit,observedSubtotalCNY=subtotal,
                blockers=reasons+['TAX_UNKNOWN','NO_VALIDITY_EVIDENCE'],quoteEligible=False)


def screen(report, folder, boards=3):
    review=snapshot()
    require(report['sha256']==review['project'],'C3A_ONLY')
    require(type(boards) is int and 1<=boards<=99999,'BOARD_COUNT')
    require(folder.is_dir() and not folder.is_symlink(),'PROOF_FOLDER')
    for name,digest in review['proof'].items():
        path=folder/name
        require(path.is_file() and not path.is_symlink() and path.resolve().parent==folder.resolve()
                and 0<path.stat().st_size<=25_000_000,'PROOF_FILE '+name)
        with path.open('rb') as handle:
            require(hashlib.file_digest(handle,'sha256').hexdigest()==digest,'PROOF_CHANGED '+name)
    shape=dimensions(report['connectorPadsMm'],review['drawing'])
    fixed={r['refs']:r for r in report['rows'] if r['channel']=='A'}
    lines=[line(item,boards,fixed[item['refs']],shape) for item in review['observations']]
    return dict(status='BLOCKED',scope='C4_EVIDENCE_SNAPSHOT',sha256=report['sha256'],
                date=review['date'],boards=boards,channel=review['channel'],shape=shape,
                lines=lines,proof=review['proof'],missingChannel='B',materialTotalCNY=None,
                verifiedSavingsCNY=None,optimizationEligible=False,allowPurchase=False,release=False)
