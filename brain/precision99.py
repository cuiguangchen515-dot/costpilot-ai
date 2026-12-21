"""BUS6 source precision diagnostics. Do not use projections for strict equality."""
from collections import Counter
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, ROUND_HALF_EVEN

GRID = Decimal('0.0001')
TENTH = Decimal('0.1')


def records(rows):
    return Counter((net, *(Decimal(str(x)) for x in values)) for net,*values in rows)


def source_precision(page, sample, source):
    # Caller has already validated numeric types, ranges, and membership of nets.
    ref = records(page['vias'])
    api = records(sample['vias'])
    actual = records(source['vias'])

    def modify(rows, xy, size):
        return Counter((net,xy(x),xy(y),size(h),size(d))
                       for net,x,y,h,d in rows.elements())

    keep = lambda x: x
    nearest = lambda x: x.quantize(GRID, rounding=ROUND_HALF_UP)
    even = lambda x: x.quantize(GRID, rounding=ROUND_HALF_EVEN)
    trunc = lambda x: x.quantize(TENTH, rounding=ROUND_DOWN)
    def count(profile):
        return sum((actual & profile).values())

    def by_key(rows, columns):
        return Counter(tuple(row[k] for k in columns) for row in rows.elements())

    def overlap(cols):
        return sum((by_key(ref,cols) & by_key(actual,cols)).values())

    profiles = dict(exact=count(ref), dimensions4=count(modify(ref,keep,nearest)),
                    all4HalfUp=count(modify(ref,nearest,nearest)),
                    all4HalfEven=count(modify(ref,even,even)))
    # Use exact net and either exact XY or an adjacent nearest 4-place grid
    # value. Ties are reported separately from a single consistent rounding rule.
    def grid_equal(a,b):
        return a==b or (b==nearest(b) and abs(a-b)<=GRID/2)
    pairs=[]
    actual_rows=list(actual.elements())
    ref_rows=list(ref.elements())
    if len(actual_rows)<=256:
        links=[(i,j) for i,a in enumerate(ref_rows) for j,b in enumerate(actual_rows)
               if a[0]==b[0] and grid_equal(a[1],b[1]) and grid_equal(a[2],b[2])]
        left=Counter(i for i,j in links)
        right=Counter(j for i,j in links)
        pairs=[(ref_rows[i],actual_rows[j]) for i,j in links if left[i]==right[j]==1]
    paired=sum(grid_equal(a[3],b[3]) and grid_equal(a[4],b[4]) for a,b in pairs)
    same_count=len(actual_rows)==len(ref_rows)
    state='UNEXPLAINED'
    if actual==ref:
        state='EXACT'
    elif same_count and profiles['dimensions4']==len(ref_rows):
        state='DIMENSIONS_4DP'
    elif same_count and max(profiles['all4HalfUp'],profiles['all4HalfEven'])==len(ref_rows):
        state='ALL_4DP'
    elif same_count and paired==len(ref_rows):
        state='GRID_COMPATIBLE'
    return dict(classification=state,sourceProfiles=profiles,netXYExact=overlap((0,1,2)),
                netExact=overlap((0,)),uniqueNetXYGrid=len(pairs),fullGridPairs=paired,
                sourceCount=len(actual_rows),apiEqualsRefTruncated=api==modify(ref,keep,trunc),
                apiSizesEqualSourceTruncated=by_key(api,(3,4))==by_key(modify(actual,keep,trunc),(3,4)),
                maxAbsDeltaMil={name:float(max(abs(a[k]-b[k]) for a,b in pairs)) if pairs else None
                                for k,name in enumerate(['x','y','hole','outer'],1)})


def snapshot_key(sample, source, state):
    # Preserve raw VIA decimals between reads, including sub-5-place changes.
    return (records(sample['vias']),state,records(source['vias']) if state in ('BOUND','UNBOUND') else None)


def folder_audit(sessions, sid, key, design,*,expected='CP98_BUS6'):
    """Inspect only an explicitly named local index from the same session."""
    from pathlib import Path
    from native99 import check_folder, parse
    from folder99 import scan99
    paths=[s.get('path') for s in sessions if isinstance(s,dict) and s.get('sessionId')==sid]
    if len(paths)!=1 or not isinstance(paths[0],str) or not paths[0]:
        return dict(folder='NOT_RUN',folderReason='NO_INDEX_PATH')
    idx=Path(paths[0])
    if not idx.is_absolute() or idx.name!=expected+'.eprj3' or idx.drive.startswith('\\'):
        return dict(folder='NOT_RUN',folderReason='NO_LOCAL_INDEX')
    try:
        data=scan99(idx)
        if data['uid']!=parse(key)[1]:
            return dict(folder='BLOCKED',folderReason='PCB_ID')
        diff=check_folder(data,design)
        if scan99(idx)['digest']!=data['digest']:
            return dict(folder='BLOCKED',folderReason='SNAPSHOT_CHANGED')
        return dict(folder='FOLDER_DIFF' if diff else 'FOLDER_FIELDS_MATCH',
                    folderDiff=diff,folderCounts=data['report'])
    except Exception as e:
        return dict(folder='BLOCKED',folderReason=type(e).__name__)
