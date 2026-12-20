"""Pre-integration gates. No tool permissions, inference, design edits or production release."""
from math import isfinite

RISKS={
    'overcurrent':'过流故障可能损坏走线或器件',
    'reverse':'输入反接时可能损坏下游器件',
    'isolation':'会破坏已要求的电气隔离边界',
    'required':'会破坏该工程已确认的必要功能',
}

def deletion_review(ref, register):
    """The safety register must be reviewed outside the model. No automatic delete path."""
    item=register.get(ref) if isinstance(register,dict) else None
    ans=dict(ref=ref,canWrite=False,release=False)
    if not isinstance(item,dict) or item.get('reviewed') is not True or not item.get('basis'):
        return dict(ans,status='BLOCKED',reason='保护责任或判定依据不明，保留原件，先核对应用条件。')
    roles=item.get('roles')
    if not isinstance(roles,list) or not roles or any(type(r)!=str or r not in RISKS for r in roles):
        if roles==['optional']:
            return dict(ans,status='REVIEW',reason='仅可生成修改计划，仍需复验功能、网络和相关保护。')
        return dict(ans,status='BLOCKED',reason='器件职责未完整分类，先确认必要约束。')
    return dict(ans,status='BLOCKED',basis=item['basis'],reason='。'.join(RISKS[k] for k in roles)
                +'。保留该功能。如需降本，比较承担相同职责且经复核的替代方案。')

def quality(metrics, *, drc, nets, safety, proof, calibrated=False):
    """Draft formula. Inputs must come from the same audited design; no editor writes."""
    result=dict(status='REVIEW',score=None,release=False)
    hard=('missingLabels','blockedLabels','bboxConflicts')
    if any(x=='FAIL' for x in (drc,nets,safety,proof)):
        return dict(result,status='BLOCKED',reason='HARD_CHECK')
    if any(type(metrics.get(k))==int and metrics[k]>0 for k in hard):
        return dict(result,status='BLOCKED',reason='LABEL_CONFLICT')
    if not all(type(metrics.get(k))==int and metrics[k]==0 for k in hard):
        return dict(result,reason='LABEL_EVIDENCE_UNKNOWN')
    ks=['readability','alignment','lengthMm','viaCount','baselineLengthMm','baselineViaCount']
    if not all(type(metrics.get(k)) in (int,float) and isfinite(metrics[k]) and metrics[k]>=0 for k in ks):
        return dict(result,reason='METRICS_UNKNOWN')
    text,align,length,vias,ref_length,ref_vias=[metrics[k] for k in ks]
    if (text>1 or align>1 or ref_length<=0 or length<=0 or type(vias)!=int or type(ref_vias)!=int
            or metrics.get('baselineComparable') is not True):
        return dict(result,reason='BASELINE_OR_SCALE')
    raw=40*text+20*align+25*min(1,ref_length/length)+15*min(1,(1+ref_vias)/(1+vias))
    result['score']=round(raw,2)
    if not calibrated or not all(x=='PASS' for x in (drc,nets,safety,proof)):
        return dict(result,reason='CALIBRATION_OR_CHECKS_REQUIRED')
    return dict(result,status='PASS' if raw>=85 else 'BLOCKED',reason='SCORE')
