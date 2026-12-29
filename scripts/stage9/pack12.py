"""Assemble one handoff with a local Git bundle and private review receipts."""
from pathlib import Path
import sys,json
from pack_c1 import build,ROOT
from review12 import audit
from review_r42 import reviewed_v2

def assemble(dest,samples,v2,bundle):
    receipt='evidence99/r42_web_v2.json'
    if reviewed_v2(v2)!=json.loads((ROOT/receipt).read_bytes()):
        raise ValueError('WEB_REVIEW')
    report=audit(samples)
    if report!=json.loads((samples/'review.json').read_bytes()):
        raise ValueError('SAMPLES')
    names={r[k] for r in report['profiles'] for k in ('base','file')}
    names.update(r['file'] for r in report['combinations'])
    names.update([report['rc'][k] for k in ('original','edited')])
    names.update(('review.json','RC_flow.json','quotes.csv'))
    from visual12 import create
    names.add('PCB.html')
    (samples/'PCB.html').write_bytes(create(samples))
    extras={'samples12/'+n:samples/n for n in names}
    extras.update({receipt:ROOT/receipt,'evidence99/Muse_return_S9_R42_Web_v2.zip':v2,
        'source/CostPilot.bundle':bundle,'docs/S9_STATUS.md':ROOT/'docs/S9_STATUS.md',
        'docs/S99_RC1_Native_Result.md':ROOT/'docs/S99_RC1_Native_Result.md'})
    build(dest,'S10_S11_S12',extras)

if __name__=='__main__':
    assemble(*(Path(x).resolve() for x in sys.argv[1:]))
