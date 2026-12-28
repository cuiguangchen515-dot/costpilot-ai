"""Explicit, optional full-repository smoke check. Never part of offline acceptance."""
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'brain'),str(Path(__file__).resolve().parent)]
import studio
from accept72 import context, plan, confirm


def run():
    if sys.argv[1:]!=['--allow-paid-deepseek'] or not studio.enabled():
        raise SystemExit('DISABLED | requires authorized source environment and individual opt-in | 0 calls')
    c=context()
    for i,(phrase,target) in enumerate([('做一块双层板','2L'),('换成另一种','4L'),('改成200套','4L')],1):
        preview=plan(c,phrase,live=True)
        if preview['status']!='PREVIEW':
            raise SystemExit('STOP %d %s'%(i,preview.get('reason','NO_PREVIEW')))
        info=preview['info']
        if (info['variant'],info['boards'])!=(target,200 if i==3 else 100):
            raise SystemExit('MISMATCH')
        # Known fixed test cases only, no user files. The CLI explicitly opts into this sequence.
        res=confirm(c,preview)
        if res['status']!='GENERATED':
            raise SystemExit('CONFIRM_BLOCKED')
        c=context(res['project'])
        print('MATCH',i,target,c['boards'],'release=false')
    print('S72 LIVE MATCH | 3 fixed turns, software only')


if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    run()
