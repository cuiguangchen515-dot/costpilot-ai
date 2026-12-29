"""S9.9-R1. Evidence only. Never alters strict comparison or DRC eligibility."""
from collections import Counter
from math import hypot


def sizes(rows):
    pairs = Counter((h, d) for _, _, _, h, d in rows)
    return dict(distinct=len(pairs), common=[
        dict(holeMil=h, outerMil=d, count=n)
        for (h, d), n in sorted(pairs.items(), key=lambda item: (-item[1], item[0]))[:8]
    ])


def via_report(expected, actual, raw):
    # Counter elements are already validated by native99.fields. No raw nets or XY leave here.
    a, b = list(expected.elements()), list(actual.elements())
    def overlap(cols):
        def project(rows):
            return Counter(tuple(r[i] for i in cols) for r in rows)
        return sum((project(a) & project(b)).values())

    projections = {'net':(0,), 'x':(1,), 'y':(2,), 'xy':(1,2), 'netXY':(0,1,2),
                   'hole':(3,), 'outer':(4,), 'size':(3,4),
                   'xySize':(1,2,3,4), 'netXYHole':(0,1,2,3), 'netXYOuter':(0,1,2,4)}
    report = dict(expected=len(a), observed=len(b), strict=sum((expected & actual).values()),
                  overlap={k:overlap(v) for k,v in projections.items()},
                  referenceSizes=sizes(a), observedSizes=sizes(raw))
    # Never force a nearest neighbour. Both directions must have exactly one candidate.
    # The 1 mil radius is solely for diagnosis. The strict gate has no such tolerance.
    if len(a) * len(b) > 100000:
        report['pairing'] = 'SKIPPED_LIMIT'
        return report
    links = [(i,j) for i,(_,x,y,_,_) in enumerate(a) for j,(_,u,v,_,_) in enumerate(b)
             if hypot(x-u,y-v) <= 1.0]
    left = Counter(i for i,j in links)
    right = Counter(j for i,j in links)
    pairs = [(a[i],b[j]) for i,j in links if left[i]==right[j]==1]
    def stats(k):
        diffs = [round(y[k]-x[k], 7) for x,y in pairs]
        return dict(changed=sum(v!=0 for v in diffs), minMil=min(diffs,default=None),
                    maxMil=max(diffs,default=None), maxAbsMil=max(map(abs,diffs),default=None))
    report['pairing'] = dict(radiusMil=1, unique=len(pairs), unpairedExpected=len(a)-len(pairs),
                             unpairedObserved=len(b)-len(pairs),
                             netChanged=sum(x[0]!=y[0] for x,y in pairs),
                             delta={k:stats(i) for i,k in enumerate(('x','y','hole','outer'),1)})
    return report
