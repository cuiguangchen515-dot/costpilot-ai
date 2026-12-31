"""Post-route silkscreen keepouts and transparent low-speed layout metrics."""
from pcb_router import VIA, apart
from intake_files import need

def rect(x,y,w,h):
    return (x-w,y-h,x+w,y+h)

def legend(a):
    return rect(*a['label'],len(a['ref'])*.42+.16,.49)

def clear_labels(parts,pads,vias,size):
    width,height=size
    obstacles=[a['box'] for a in parts]
    obstacles.extend(rect(p['x'],p['y'],p['w']/2+.04,p['h']/2+.04) for p in pads)
    obstacles.extend(rect(v['x'],v['y'],VIA/2,VIA/2) for v in vias)
    labels={a['ref']:legend(a) for a in parts}
    def good(box):
        return (min(box[0],box[1],width-box[2],height-box[3])>=.28-1e-7 and
                all(apart(box,b)>=.12-1e-7 for b in obstacles) and
                all(apart(box,b)>=.12-1e-7 for b in labels.values()))
    moves=[]
    for a in parts:
        ref=a['ref']
        box=labels.pop(ref)
        if not good(box):
            x,y=a['label']
            for i in range(1,21):
                offsets=[(d,e) for d in range(-i,i+1) for e in range(-i,i+1) if max(abs(d),abs(e))==i]
                for dx,dy in sorted(offsets,key=lambda p:p[0]**2+p[1]**2):
                    a['label']=[round(x+.2*dx,3),round(y+.2*dy,3)]
                    box=legend(a)
                    if good(box):
                        break
                else:
                    continue
                break
            else:
                need(False,'布线后丝印空间不足 · '+ref)
            moves.append(dict(ref=ref,before=[x,y],after=a['label']))
        labels[ref]=box
    return moves

def metrics(board,moves):
    nets={}
    for p in board['pads']:
        if p['net']:
            nets.setdefault(p['net'],[]).append((p['x'],p['y']))
    # Pad-center HPWL is a reference, not a bound with diagonal moves. Nets
    # can require longer routes even without obstacles. Not an electrical grade.
    hpwl=sum(max(axis)-min(axis) for points in nets.values() for axis in zip(*points))
    wire=board['length']
    efficiency=min(1,hpwl/max(.001,wire))
    align=board['quality']['alignmentPercent']/100
    via_ratio=len(board['vias'])/max(1,len(board['pads']))
    score=round(35*align+45*efficiency+20*max(0,1-via_ratio),1)
    return dict(score=score,hpwlMm=round(hpwl,3),lengthMm=wire,efficiency=round(efficiency,4),
                viasPerPad=round(via_ratio,4),alignedPercent=board['quality']['alignmentPercent'],
                clearanceMm=.12,edgeMm=.28,relocated=moves,remainingLabelConflicts=0)

def improve(pads,size,original):
    """One alternate net order. Prefer fewer vias without a large length penalty."""
    from math import hypot
    from collections import Counter
    from pcb_router import route
    def stats(paths):
        tracks,vias=paths
        length=sum(hypot(t['x']-t['u'],t['y']-t['v']) for t in tracks)
        return dict(lengthMm=round(length,2),vias=len(vias),segments=len(tracks))
    before=stats(original)
    result=dict(before=before,selected='default')
    if not original[1] or len(pads)>40:
        return original,result
    degree=Counter(p['net'] for p in pads if p['net'])
    order=sorted(degree,key=lambda n:(-degree[n],n))
    trial,_=route(pads,order,size,None)
    if trial:
        b=stats(trial)
        result.update(alternate=b)
        if (b['vias']<=before['vias'] and b['lengthMm']<=before['lengthMm']*1.05 and
                b['lengthMm']+3*b['vias']+.1*b['segments'] <
                before['lengthMm']+3*before['vias']+.1*before['segments']):
            result.update(selected='fanout')
            return trial,result
    return original,result
